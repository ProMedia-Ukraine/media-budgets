#!/usr/bin/env python3
"""
Оплата висвітлення діяльності, реклами й медійних послуг розпорядниками ДЕРЖАВНОГО бюджету:
міністерства та інші ЦОВи, обласні й районні державні (військові) адміністрації, Апарат ВР, суди тощо.

Як відбираємо платежі (програм сотні, тому не за назвою програми, а за кожним платежем):
  1. Перелік програм: усі програми «керівництва та управління» (код закінчується на 010) кожного
     головного розпорядника плюс програми, у назві яких є інформаційні слова (комунікації, висвітлення,
     популяризація, іномовлення тощо). Програми функції 0830 не беремо — вони вже в state.json.
  2. Для кожного робочого дня й програми завантажуємо платежі з Є-Data, лишаємо тільки державний бюджет
     (budgetCode 9900000000: коди програм місцевих бюджетів можуть збігатися з державними).
  3. Платіж медійний, якщо (а) отримувач — медіа з Атласу ПроМедіа, або (б) призначення містить явні слова
     про висвітлення/рекламу/ефір/публікацію, або (в) отримувач схожий на медіа й оплачено «інформаційні
     послуги». КЕКВ має бути 2240/2210/2282. Хибні збіги (правові бази, ПЗ, банери, підписки, навчання) відкидаємо.

  python state_coverage.py --years 2025 2026 --out ../widget/data/coverage-state.json
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coverage import API, KEEP, BROAD, EXCLUDE, MEDIA_RECIP, STRONG, GOV, http_json  # noqa: E402

PROG_API = "https://api.openbudget.gov.ua/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year={y}"
STATE_BUDGET = "9900000000"
INFO = re.compile(r"(інформ\w* (політик|безпек|суверен|забезпеч\w* діяльн)|комунікац|висвітл|популяриз|іномовл|медіа|"
                  r"телерад|мовлен|позитивн\w* імідж|дезінформ)", re.I)
ATLAS = "https://atlas.promedia.report/data/registry.json"


def programs(year, skip):
    raw = urllib.request.urlopen(urllib.request.Request(PROG_API.format(y=year), headers={"User-Agent": "ProMedia-media-budgets/1.0"}), timeout=180).read()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8", "replace")), delimiter=";"))
    need = {"BUDG_TYP", "COD_CONS_PK", "COD_CONS_PK_NAME"}
    if not rows or not need <= set(rows[0]):
        raise SystemExit("ЗУПИНКА: змінився формат довідника програм держбюджету")
    names = {r["COD_CONS_PK"]: r["COD_CONS_PK_NAME"] for r in rows if r["BUDG_TYP"] == "D"}
    heads = {c[:3]: n for c, n in names.items() if len(c) == 7 and c.endswith("0000")}
    out = {}
    for c, n in names.items():
        if len(c) != 7 or c.endswith("000") or c in skip:
            continue
        if c.endswith("010") or INFO.search(n):
            out[c] = {"name": n, "head": heads.get(c[:3], "")}
    return out


def atlas_codes():
    from recipients import load_atlas
    return {c: v[0] for c, v in load_atlas().items() if v}


CONTENT = re.compile(r"(виробництв\w*|вир\.)\s+(та\s+\w+\s+)?(\w+\s+){0,3}(відеорол|вiдеорол|серіал|серiал|фільм|фiльм|контент|"
                     r"телепрограм|радіопрограм|радiопрограм|програм\w* для|подкаст|аудіовізуал|аудiовiзуал|інф\w*\.? ?прод|iнф\w*\.? ?прод|ток-шоу|шоу)", re.I)
EXCLUDE_STATE = re.compile(r"(\bПЗ\b|програмн|асфальт|ІАСУ|IАСУ|дослідж\w* (фіз|ґрунт|зраз)|експертиз|оцінк\w* майн|вистав\w* (робіт|досягн)|"
                           r"оголошен\w* (про|щодо) (виклик|розгляд)|судов\w* виклик|моніторинг|монiторинг|Kadrex|доступ\w* до|"
                           r"календар|передплат)", re.I)
EXCLUDE_RECIP = re.compile(r"(Укрпошт)", re.I)


def classify(t, atlas):
    d = t.get("payment_details") or ""
    r = t.get("recipt_name") or ""
    if str(t.get("kekv")) not in ("2240", "2210", "2282"):
        return None
    if EXCLUDE.search(d) or EXCLUDE.search(r) or EXCLUDE_STATE.search(d) or EXCLUDE_RECIP.search(r):
        return None
    if CONTENT.search(d):
        return "content"
    if str(t.get("recipt_edrpou") or "") in atlas and (STRONG.search(d) or re.search(r"(iнф|інф)\w*\.? ?(посл|прод|матер)", d, re.I)):
        return "atlas"
    if GOV.search(r) and not MEDIA_RECIP.search(r):
        return None
    if STRONG.search(d):
        return "purpose"
    if MEDIA_RECIP.search(r) and re.search(r"(інформаційн|iнформацiйн)\w*\s+(послуг|продукц|матер)", d, re.I):
        return "recipient"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--state", default="../widget/data/state.json")
    ap.add_argument("--out", default="../widget/data/coverage-state.json")
    ap.add_argument("--cache-dir", default=".cache/coverage-state")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--no-refresh", action="store_true")
    ap.add_argument("--offline", action="store_true", help="лише з кешу, без запитів (для тестової версії): позначає, по яку дату дані повні")
    ap.add_argument("--since", help="для тестів: почати з цієї дати (YYYY-MM-DD)")
    a = ap.parse_args()
    os.makedirs(a.cache_dir, exist_ok=True)
    today = date.today()
    fresh_from = "9999" if (a.no_refresh or a.offline) else (today - timedelta(days=45)).isoformat()

    st = json.load(open(a.state, encoding="utf-8"))
    skip = {p["code"] for p in st["programs"]}
    progs = {y: programs(y, skip) for y in a.years}
    # Робочі дні — запит на кожну програму; вихідні — ОДИН запит «усі платежі за день» (у вихідні їх мало,
    # але Казначейство теж працює, особливо наприкінці року), далі розкладаємо за програмами самі.
    jobs = []
    for y in a.years:
        d = date(y, 1, 1)
        while d.year == y and d < today:
            if not a.since or d.isoformat() >= a.since:
                if d.weekday() >= 5:
                    jobs.append(("*", d.isoformat()))
                else:
                    for k in progs[y]:
                        jobs.append((k, d.isoformat()))
            d += timedelta(days=1)
    print(f"Програм: {', '.join(f'{y}: {len(p)}' for y, p in progs.items())}; запитів: {len(jobs)}", file=sys.stderr)

    atlas = atlas_codes()
    print(f"Медіа з Атласу за ЄДРПОУ: {len(atlas)}", file=sys.stderr)

    def keep(rows):
        # у кеш — лише кандидати (широкий фільтр або медійний отримувач), щоб кеш не важив гігабайти
        return [x for x in rows if BROAD.search((x.get("payment_details") or "") + " " + (x.get("recipt_name") or ""))
                or MEDIA_RECIP.search(x.get("recipt_name") or "") or str(x.get("recipt_edrpou") or "") in atlas]

    def fetch(url, what):
        data = http_json(url)
        if isinstance(data, dict):
            raise RuntimeError(f"{what}: {data.get('errorMessage')}")
        if data and not {"payment_details", "recipt_name", "kekv", "amount", "budgetCode", "kpk"} <= set(data[0]):
            raise SystemExit("ЗУПИНКА: Є-Data змінила формат відповіді")
        return [x for x in data if str(x.get("budgetCode") or "") == STATE_BUDGET]

    def work(k, day):
        if k == "*":
            cache = os.path.join(a.cache_dir, f"ALL_{day}.json")
            if os.path.exists(cache) and day < fresh_from:
                return json.load(open(cache, encoding="utf-8"))
            wanted = set(progs[int(day[:4])])
            by = defaultdict(list)
            for x in fetch(f"{API}?startdate={day}&enddate={day}", f"* {day}"):
                if str(x.get("kpk") or "") in wanted:
                    by[str(x["kpk"])].append(x)
            res = {kk: {"n": len(v), "sum": round(sum(float(x.get("amount") or 0) for x in v), 2),
                        "rows": keep([{f: x.get(f) for f in KEEP} for x in v])} for kk, v in by.items()}
            json.dump(res, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
            return res
        cache = os.path.join(a.cache_dir, f"{k}_{day}.json")
        if os.path.exists(cache) and day < fresh_from:
            return json.load(open(cache, encoding="utf-8"))
        data = fetch(f"{API}?startdate={day}&enddate={day}&kpk={k}", f"{k} {day}")
        res = {"n": len(data), "sum": round(sum(float(x.get("amount") or 0) for x in data), 2),
               "rows": keep([{f: x.get(f) for f in KEEP} for x in data])}
        json.dump(res, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return res

    complete_through = None
    if a.offline:
        have = set(os.listdir(a.cache_dir))
        cached = lambda k, d: f"{'ALL' if k == '*' else k}_{d}.json" in have
        missing_days = sorted({d for k, d in jobs if not cached(k, d)})
        complete_through = {"missingDays": len(missing_days), "missingFrom": missing_days[:1], "missingTo": missing_days[-1:]}
        jobs = [(k, d) for k, d in jobs if cached(k, d)]
        print(f"Офлайн: бракує днів {len(missing_days)} ({missing_days[:1]}…{missing_days[-1:]}); запитів із кешу: {len(jobs)}", file=sys.stderr)

    rows, errors, done, scanned = [], [], 0, defaultdict(lambda: [0, 0.0])
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(work, k, d): (k, d) for k, d in jobs}
        for f in as_completed(futs):
            done += 1
            k, d = futs[f]
            try:
                res = f.result()
                for kk, r in (res.items() if k == "*" else [(k, res)]):
                    rows.extend(r["rows"])
                    s = scanned[(d[:4], kk)]; s[0] += r["n"]; s[1] += r["sum"]
            except Exception as e:  # noqa
                if type(e).__name__ == "Blocked":  # портал обмежив доступ: зупиняємось, а не тиснемо далі
                    print(str(e), file=sys.stderr)
                    ex.shutdown(wait=False, cancel_futures=True)
                    sys.exit(3)
                errors.append(str(e))
            if done % 2000 == 0:
                print(f"  {done}/{len(jobs)}", file=sys.stderr, flush=True)
    if len(errors) > 0.02 * len(jobs):
        print(f"Забагато помилок ({len(errors)}): {errors[:3]}", file=sys.stderr)
        sys.exit(1)

    seen, hits = set(), []
    for t in rows:
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        why = classify(t, atlas)
        if why:
            t["why"] = why
            hits.append(t)

    def rkey(t):
        e = str(t.get("recipt_edrpou") or "").strip()
        return e if e.strip("0").isdigit() else "name:" + re.sub(r"\s+", " ", t.get("recipt_name") or "").strip()

    allprogs = {}
    for y in a.years:
        allprogs.update(progs[y])
    recips, payers = {}, {}
    for t in hits:
        y, amt = t["trans_date"][:4], float(t["amount"] or 0)
        k = str(t.get("kpk") or "")
        head = allprogs.get(k, {}).get("head", "")
        rk = rkey(t)
        r = recips.setdefault(rk, {"key": rk, "name": re.sub(r"\s+", " ", t.get("recipt_name") or "").strip(),
                                   "masked": not rk[0].isdigit(), "atlas": atlas.get(rk), "years": {}, "payers": defaultdict(float),
                                   "examples": []})
        ry = r["years"].setdefault(y, {"total": 0.0, "n": 0}); ry["total"] += amt; ry["n"] += 1
        pe = str(t.get("payer_edrpou") or "")
        r["payers"][pe] += amt
        r["examples"].append([t["trans_date"][:10], t.get("payer_name"), round(amt, 2), (t.get("payment_details") or "")[:200], t["why"], t.get("id"), pe])
        p = payers.setdefault(pe, {"edrpou": pe, "name": t.get("payer_name"), "head": head, "kpk": defaultdict(float),
                                   "years": {}, "recipients": defaultdict(float)})
        py = p["years"].setdefault(y, {"total": 0.0, "n": 0}); py["total"] += amt; py["n"] += 1
        p["kpk"][k] += amt; p["recipients"][rk] += amt

    out_r = []
    for r in recips.values():
        r["payers"] = sorted([[e, round(v, 2)] for e, v in r["payers"].items()], key=lambda x: -x[1])[:15]
        r["examples"] = sorted(r["examples"], key=lambda x: (-x[2]))[:12]
        for v in r["years"].values():
            v["total"] = round(v["total"], 2)
        out_r.append(r)
    out_r.sort(key=lambda r: -sum(v["total"] for v in r["years"].values()))
    out_p = []
    for p in payers.values():
        p["kpk"] = {k: round(v, 2) for k, v in p["kpk"].items()}
        p["recipients"] = sorted([[e, round(v, 2)] for e, v in p["recipients"].items()], key=lambda x: -x[1])[:20]
        for v in p["years"].values():
            v["total"] = round(v["total"], 2)
        out_p.append(p)
    out_p.sort(key=lambda p: -sum(v["total"] for v in p["years"].values()))

    heads = defaultdict(lambda: {"years": defaultdict(float)})
    for p in out_p:
        h = heads[p["head"] or "Інші"]
        for y, v in p["years"].items():
            h["years"][y] += v["total"]

    out = {
        "source": "Є-Data (api.spending.gov.ua), програми «керівництва та управління» й інформаційні програми державного бюджету",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "years": a.years,
        "programs": {y: {k: v["name"] for k, v in progs[y].items()} for y in a.years},
        "scanned": {f"{y}:{k}": [n, round(s, 2)] for (y, k), (n, s) in scanned.items()},
        "heads": {h: {y: round(v, 2) for y, v in d["years"].items()} for h, d in heads.items()},
        "recipients": out_r,
        "payers": out_p,
        "hitIds": sorted(int(t["id"]) for t in hits if str(t.get("id") or "").isdigit()),
        "errors": len(errors),
        "incomplete": complete_through,
    }
    tmp = a.out + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.out)
    tot = defaultdict(float)
    for r in out_r:
        for y, v in r["years"].items():
            tot[y] += v["total"]
    print(f"Медійних платежів: {len(hits)}; отримувачів {len(out_r)}; платників {len(out_p)}; "
          + "; ".join(f"{y}: {v/1e6:.1f} млн" for y, v in sorted(tot.items())), file=sys.stderr)


if __name__ == "__main__":
    main()
