#!/usr/bin/env python3
"""
Незалежний контроль якості опублікованих даних. Працює з тим, що вже лежить у widget/data,
і звертається до API напряму, без кешу збирачів.

  recheck       Випадкова вибірка опублікованих платежів (отримувачі, відомства, оплата висвітлення):
                кожен заново шукаємо в Є-Data за кодом платника/отримувача й датою. Платіж має знайтися
                з тим самим номером, сумою й датою. Будь-яка розбіжність — помилка.
  completeness  Кілька випадкових робочих днів закритого періоду завантажуємо ЦІЛКОМ (усі платежі країни за день)
                і застосовуємо до них ті самі правила відбору. Кожен медійний платіж, який мав потрапити в дані,
                мусить там бути: так перевіряємо, що збір за програмами нічого не губить.
  gold          Еталонна вибірка платежів, розмічена людиною (qa/gold.jsonl): міряємо точність правил відбору.
  sources       Підсумки звірок з незалежними джерелами, які вже записали збирачі (Казначейство ↔ бюджети,
                Є-Data ↔ звіти бюджетів, Є-Data ↔ касові видатки відомств).

Результат — widget/data/qa.json (показується на сайті в розділі «Перевірка даних») і код виходу 1, якщо щось не так.

  python qa.py --data ../widget/data --out ../widget/data/qa.json --sample 200 --days 2
"""
import argparse
import glob
import json
import os
import random
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EDATA = "https://api.spending.gov.ua/api/v2/api/transactions/"
SAMPLE = 200          # скільки опублікованих платежів щомісяця перевіряти повторно
DAYS = 2              # скільки випадкових днів завантажувати цілком
MIN_PRECISION = 0.95  # мінімальна точність на еталонній вибірці


def http_json(url, timeout=300, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets-QA/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa
            last = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def ld(p):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def collect_sample_pool(D):
    """(джерело, дата, сума, id, платник, отримувач) з усіх опублікованих файлів."""
    pool = []
    for f in glob.glob(f"{D}/orgs/*.json"):
        for p in (ld(f) or {}).get("payments", []):
            if len(p) >= 9 and p[6]:
                pool.append(("Хто отримує гроші", p[0], p[2], p[6], p[7], p[8]))
    for f in glob.glob(f"{D}/agencies/*.json"):
        for p in (ld(f) or {}).get("payments", []):
            if len(p) >= 10 and p[7]:
                pool.append(("Відомства", p[0], p[2], p[7], p[8], p[9]))
    cov = ld(f"{D}/coverage.json")
    for r in (cov or {}).get("recipients", []):
        for e in r.get("examples", []):
            if e.get("id"):
                pool.append(("Оплата висвітлення (місцеві)", e["date"], e["amount"], e["id"], e.get("payerCode"), r["key"] if r["key"].isdigit() else None))
    cs = ld(f"{D}/coverage-state.json")
    for r in (cs or {}).get("recipients", []):
        for e in r.get("examples", []):
            if len(e) >= 7 and e[5]:
                pool.append(("Органи держвлади платять медіа", e[0], e[2], e[5], e[6], r["key"] if r["key"].isdigit() else None))
    return pool


def recheck(D, n, seed):
    pool = collect_sample_pool(D)
    rnd = random.Random(seed)
    sample = rnd.sample(pool, min(n, len(pool)))
    res = {"pool": len(pool), "checked": 0, "ok": 0, "errors": [], "unreachable": 0}
    for src, d, amt, pid, payer, recip in sample:
        q = f"payers_edrpous={payer}" if payer and str(payer).isdigit() else (f"recipt_edrpous={recip}" if recip else None)
        if not q:
            continue
        def find():
            rows = http_json(f"{EDATA}?{q}&startdate={d}&enddate={d}", timeout=120)
            return next((r for r in rows if str(r.get("id")) == str(pid)), None)
        good = lambda h: h and abs(float(h.get("amount") or 0) - float(amt)) < 0.01 and str(h.get("trans_date", ""))[:10] == d
        try:
            hit = find()
            if not good(hit):  # Є-Data часом віддає неповну відповідь: перепитуємо, перш ніж визнати розбіжність
                time.sleep(20)
                hit = find()
                res["retried"] = res.get("retried", 0) + 1
        except Exception:  # noqa
            res["unreachable"] += 1
            continue
        res["checked"] += 1
        if good(hit):
            res["ok"] += 1
        else:
            res["errors"].append({"source": src, "date": d, "amount": amt, "id": pid,
                                  "problem": "немає в Є-Data" if not hit else f"сума в Є-Data {hit.get('amount')}"})
    return res


def completeness(D, days, seed):
    from state_coverage import classify, STATE_BUDGET  # noqa
    from coverage import is_media_payment  # noqa
    from recipients import load_atlas  # noqa
    cs, cov = ld(f"{D}/coverage-state.json"), ld(f"{D}/coverage.json")
    atlas = {c: v[0] for c, v in load_atlas().items() if v}
    # закритий період: робочі дні до кінця попереднього місяця, в межах зібраних років
    yrs = [int(y) for y in (cs or cov or {}).get("years", [])]
    if not yrs:
        return {"days": [], "note": "немає даних для перевірки"}
    first, last = date(min(yrs), 1, 1), date.today().replace(day=1) - timedelta(days=1)
    alld = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    rnd = random.Random(seed)
    out = {"days": [], "missing": []}
    st_progs = set()
    for y, ps in (cs or {}).get("programs", {}).items():
        st_progs |= set(ps)
    loc_kpk = set((cov or {}).get("kpks", []))
    have_st = set((cs or {}).get("hitIds", []))
    have_loc = set((cov or {}).get("hitIds", []))
    for d in rnd.sample(alld, min(days, len(alld))):
        ds = d.isoformat()
        try:
            rows = http_json(f"{EDATA}?startdate={ds}&enddate={ds}", timeout=900)
        except Exception as e:  # noqa
            out["days"].append({"date": ds, "error": str(e)[:200]})
            continue
        exp_st = exp_loc = found_st = found_loc = 0
        for t in rows:
            k = str(t.get("kpk") or "")
            tid = int(t["id"]) if str(t.get("id") or "").isdigit() else None
            if cs and str(t.get("budgetCode") or "") == STATE_BUDGET and k in st_progs and classify(t, atlas):
                exp_st += 1
                if tid in have_st:
                    found_st += 1
                else:
                    out["missing"].append({"set": "state", "date": ds, "id": tid, "payer": t.get("payer_name"), "recipient": t.get("recipt_name"), "amount": t.get("amount")})
            if cov and str(t.get("budgetCode") or "") != STATE_BUDGET and k in loc_kpk and is_media_payment(t):
                exp_loc += 1
                if tid in have_loc:
                    found_loc += 1
                else:
                    out["missing"].append({"set": "local", "date": ds, "id": tid, "payer": t.get("payer_name"), "recipient": t.get("recipt_name"), "amount": t.get("amount")})
        out["days"].append({"date": ds, "payments": len(rows), "state": [found_st, exp_st], "local": [found_loc, exp_loc]})
    out["missing"] = out["missing"][:50]
    return out


def gold(path):
    if not os.path.exists(path):
        return None
    from state_coverage import classify  # noqa
    from recipients import load_atlas  # noqa
    atlas = {c: v[0] for c, v in load_atlas().items() if v}
    items = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
    tp = fp = fn = tn = 0
    wrong = []
    for it in items:
        t = {"payment_details": it["details"], "recipt_name": it["recipient"], "recipt_edrpou": it.get("recipientCode") or "", "kekv": it.get("kekv")}
        pred = classify(t, atlas) is not None
        truth = it["label"] != "not_media"
        if pred and truth: tp += 1
        elif pred and not truth: fp += 1; wrong.append({**it, "predicted": "media"})
        elif truth: fn += 1; wrong.append({**it, "predicted": "not_media"})
        else: tn += 1
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    return {"items": len(items), "confirmed": all(it.get("confirmed") for it in items), "precision": prec, "recall": rec, "accuracy": (tp + tn) / len(items) if items else None, "wrong": wrong[:30]}


def regression(path):
    if not os.path.exists(path):
        return None
    from recipients import is_gov  # noqa
    from state_coverage import classify  # noqa
    cases = json.load(open(path, encoding="utf-8"))
    failed = []
    for c in cases.get("is_gov", []):
        if bool(is_gov(c["name"])) != c["expect"]:
            failed.append(f"орган влади? «{c['name']}» → {not c['expect']}")
    for c in cases.get("state_classify", []):
        got = classify({"payment_details": c["details"], "recipt_name": c["recipient"], "kekv": c["kekv"]}, {}) is not None
        if got != c["expect"]:
            failed.append(f"медійний? «{c['details'][:60]}» → {got} ({c.get('why', '')})")
    return {"cases": len(cases.get("is_gov", [])) + len(cases.get("state_classify", [])), "failed": failed}


def review_list(D, n=30):
    """Найбільші організації, роль яких не підтверджена Атласом медіа: на ручний перегляд перед публікацією."""
    r = ld(f"{D}/recipients.json")
    if not r:
        return []
    out = [{"name": o["name"], "edrpou": o["edrpou"], "role": o["role"], "region": o.get("region"),
            "total": round(sum(v["total"] for v in o["years"].values()), 2)}
           for o in r["orgs"] if not o.get("atlas")]
    return sorted(out, key=lambda x: -x["total"])[:n]


def sources(D):
    s = {}
    m = ld(f"{D}/media.json")
    if m and m.get("verification"):
        v = m["verification"]
        s["treasury_local"] = v if isinstance(v, dict) else {"checks": v}
    st = ld(f"{D}/state.json")
    if st and st.get("verification"):
        s["treasury_state"] = st["verification"]
    r = ld(f"{D}/recipients.json")
    if r and r.get("check") and m:
        lm = {int(k): v for k, v in m["lastMonth"].items()}
        agg = {}
        for c in r["check"]:
            y = int(c["year"])
            if y not in lm or "edataMonthly" not in c:
                continue
            L = lm[y]
            b = next((b for b in m["budgets"] if b["code"] == c["budget"]), None)
            ob = sum((b["years"].get(c["year"]) or {}).get("monthly", [])[:L]) if b else 0
            ed = sum(c["edataMonthly"][:L])
            a = agg.setdefault(c["year"], {"openbudget": 0, "edata": 0, "budgets": 0, "within10": 0})
            if ob > 0:
                a["openbudget"] += ob; a["edata"] += ed; a["budgets"] += 1
                if 0.9 <= ed / ob <= 1.1:
                    a["within10"] += 1
        s["edata_vs_reports_local"] = agg
    ag = ld(f"{D}/agencies.json")
    if ag:
        s["edata_vs_treasury_agencies"] = [{"agency": a["id"], "year": y,
                                            "fact": sum(c["fact"] for c in ag["check"] if c["agency"] == a["id"] and c["year"] == y),
                                            "edata": sum(c["edata"] for c in ag["check"] if c["agency"] == a["id"] and c["year"] == y)}
                                           for a in ag["agencies"] for y in sorted({c["year"] for c in ag["check"]})]
    return s


def prozorro_gaps(D, min_amount=50000):
    """Перехресна перевірка повноти: органи влади з медійними договорами в Prozorro (за кодом ЄДРПОУ замовника),
    чиїх платежів немає ні в оплаті висвітлення, ні серед платежів за 8410/8420. Не помилка сама по собі
    (договір може бути не оплачено або оплачено з іншої програми), а підказка, де дані можуть бути неповні.
    Додано 20.12.2026 після випадку Городоцької громади Хмельницької обл."""
    pz = ld(f"{D}/prozorro.json") or {}
    if "buyerId" not in pz.get("fields", []):
        return None
    F = {k: i for i, k in enumerate(pz["fields"])}
    known = set()
    for c in (ld(f"{D}/coverage.json") or {}).get("payers", []):
        known.add(str(c.get("key")))
    for f in ("recipients.json", "recipients-state.json"):
        for o in (ld(f"{D}/{f}") or {}).get("orgs", []):
            known.add(str(o.get("edrpou")))
            for pp in o.get("payers") or []:
                if pp.get("edrpou"):
                    known.add(str(pp["edrpou"]))
    agg = {}
    for r in pz["contracts"]:
        b = r[F["buyerId"]]
        if not r[F["media"]] or not b or r[F["buyerType"]] != "Органи влади й місцевого самоврядування":
            continue
        a = agg.setdefault(b, {"buyerId": b, "buyer": r[F["buyer"]], "contracts": 0, "amount": 0.0, "examples": []})
        a["contracts"] += 1; a["amount"] += r[F["amount"]]
        if len(a["examples"]) < 2:
            a["examples"].append(r[F["tenderID"]])
    withc = [a for a in agg.values() if a["amount"] >= min_amount]
    gaps = sorted([a for a in withc if a["buyerId"] not in known], key=lambda a: -a["amount"])
    return {"buyers": len(withc), "withoutPayments": len(gaps), "share": round(len(gaps) / len(withc), 3) if withc else None,
            "amountWithoutPayments": round(sum(a["amount"] for a in gaps), 2), "top": [{**a, "amount": round(a["amount"], 2)} for a in gaps[:30]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    ap.add_argument("--out", default="../widget/data/qa.json")
    ap.add_argument("--sample", type=int, default=SAMPLE)
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--gold", default="qa/gold.jsonl")
    ap.add_argument("--min-precision", type=float, default=MIN_PRECISION)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--skip", nargs="*", default=[])
    a = ap.parse_args()
    seed = a.seed if a.seed is not None else int(time.time())
    out = {"generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seed": seed}
    bad = []
    if "recheck" not in a.skip:
        out["recheck"] = recheck(a.data, a.sample, seed)
        if out["recheck"]["errors"]:
            bad.append(f"повторна вибірка: {len(out['recheck']['errors'])} розбіжностей")
        if out["recheck"]["checked"] < 0.8 * min(a.sample, out["recheck"]["pool"]):
            bad.append("повторна вибірка: замало перевірених платежів (API недоступне?)")
    if "completeness" not in a.skip:
        out["completeness"] = completeness(a.data, a.days, seed)
        for dd in out["completeness"]["days"]:
            for k in ("state", "local"):
                f, e = dd.get(k, [0, 0])
                if e and f < e:
                    bad.append(f"повнота {dd['date']} ({k}): знайдено {f} з {e} медійних платежів дня")
    g = gold(a.gold)
    if g:
        out["gold"] = g
        if g["precision"] is not None and g["precision"] < a.min_precision:
            bad.append(f"еталонна вибірка: точність {g['precision']:.1%} нижче {a.min_precision:.0%}")
    rg = regression("qa/regression.json")
    if rg:
        out["regression"] = rg
        if rg["failed"]:
            bad.append(f"регресійні тести: {len(rg['failed'])} з {rg['cases']} не пройдено")
    out["reviewList"] = review_list(a.data)
    out["sources"] = sources(a.data)
    out["prozorroGaps"] = prozorro_gaps(a.data)
    out["problems"] = bad
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k not in ("sources",)}, ensure_ascii=False, indent=1)[:3000])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
