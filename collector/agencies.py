#!/usr/bin/env python3
"""
Картки ключових медійних відомств держбюджету в чотирьох розрізах бюджетної класифікації:
  * відомчому (головний розпорядник і його розпорядники нижчого рівня — платники в Є-Data),
  * програмному (КПКВК: план і касове виконання з «Відкритого бюджету»),
  * функціональному (ФКВ кожної програми за довідником KPK),
  * економічному (КЕКВ: рахуємо з усіх казначейських платежів Є-Data, бо «Відкритий бюджет»
    віддає економічний розріз лише для держбюджету загалом).
Плюс отримувачі коштів і повний список платежів відомства.

Незалежна перевірка: сума платежів Є-Data за програмою має покривати касове виконання програми
з «Відкритого бюджету» (звіт Казначейства) — частку покриття записуємо в check.

  python agencies.py --years 2025 2026 --out ../widget/data/agencies.json --details-dir ../widget/data/agencies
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
from coverage import API as EDATA, http_json  # noqa: E402

OB = "https://api.openbudget.gov.ua"
STATE_BUDGET = "9900000000"
AGENCIES = [
    {"id": "mincult", "name": "Міністерство культури (апарат і програми)", "prefix": "3801",
     "note": "У 2024 році — Мінкультури та інформаційної політики, у 2025 — Мінкультури та стратегічних комунікацій, з 2026 — Міністерство культури. У 2025 році сюди входила й програма телемарафону, Укрінформу та іномовлення (3801020), з 2026 вона в Держкомтелерадіо."},
    {"id": "derzhkom", "name": "Державний комітет телебачення і радіомовлення", "prefix": "3802", "prefixFrom": {2026: "0418"},
     "note": "До 2025 року в бюджеті в розділі Мінкульту (коди 3802…), з 2026 — у розділі Кабміну (коди 0418…; у 2025 цими кодами позначали Комісію з регулювання азартних ігор). Через нього фінансуються Суспільне (НСТУ), а з 2026 — і телемарафон «Єдині новини», Укрінформ, іномовлення."},
    {"id": "natsrada", "name": "Національна рада з питань телебачення і радіомовлення", "prefix": "6441",
     "note": "Регулятор у сфері медіа."},
    {"id": "rada", "name": "Апарат Верховної Ради (Управління справами)", "prefix": "011",
     "note": "Повний бюджет парламенту; медійна частина — програма парламентського мовлення та «Голос України»."},
]
def prefix_of(ag, year):
    """Код (префікс КПКВК) відомства в конкретному році: при реорганізаціях коди змінюються."""
    pf = ag["prefix"]
    for y0, p in sorted((ag.get("prefixFrom") or {}).items()):
        if int(year) >= y0:
            pf = p
    return pf


KEEP = ["id", "trans_date", "amount", "payer_edrpou", "payer_name", "recipt_edrpou", "recipt_name", "payment_details", "kekv", "kpk"]


def get(url, timeout=300):
    req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--out", default="../widget/data/agencies.json")
    ap.add_argument("--details-dir", default="../widget/data/agencies")
    ap.add_argument("--cache-dir", default=".cache/agencies")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-refresh", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.cache_dir, exist_ok=True)
    os.makedirs(a.details_dir, exist_ok=True)
    today = date.today()
    fresh_from = "9999" if a.no_refresh else (today - timedelta(days=45)).isoformat()

    kpk_dir = json.loads(get(f"{OB}/items/KPK"))
    fkv = {x["id"]: (x["code"], x.get("name")) for x in json.loads(get(f"{OB}/items/FKV"))}
    kekv_names = {x["code"]: x["name"] for x in json.loads(get(f"{OB}/items/KEKV"))}
    if not kpk_dir or "idFkv" not in kpk_dir[0] or not kekv_names:
        raise SystemExit("ЗУПИНКА: довідники KPK/FKV/KEKV змінили формат")

    def fk_of(code, y):
        for x in kpk_dir:
            if x["code"] == code and (x.get("datefrom") or "0") <= f"{y}-12-31" and (x.get("dateto") or "9999") >= f"{y}-01-01":
                return fkv.get(x["idFkv"], (None, None))
        return (None, None)

    # 1. Програмний розріз з «Відкритого бюджету»
    progs = {ag["id"]: {} for ag in AGENCIES}
    last_month = {}
    for y in a.years:
        raw = get(f"{OB}/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year={y}").decode("utf-8", "replace")
        rows = list(csv.DictReader(io.StringIO(raw), delimiter=";"))
        need = {"REP_PERIOD", "BUDG_TYP", "FUND_TYP", "COD_CONS_PK", "COD_CONS_PK_NAME", "PLAN_CORR_YEAR_AMT", "DONE_PERIOD_AMT"}
        if not rows or not need <= set(rows[0]):
            raise SystemExit("ЗУПИНКА: формат звіту за програмами змінився")
        lm = max(int(r["REP_PERIOD"][:2]) for r in rows)
        last_month[y] = lm
        for r in rows:
            c = r["COD_CONS_PK"]
            if r["BUDG_TYP"] != "D" or r["FUND_TYP"] != "T" or len(c) != 7 or c.endswith("000"):
                continue
            m = int(r["REP_PERIOD"][:2])
            for ag in AGENCIES:
                if c.startswith(prefix_of(ag, y)):
                    p = progs[ag["id"]].setdefault(c, {"code": c, "name": r["COD_CONS_PK_NAME"], "years": {}})
                    py = p["years"].setdefault(str(y), {"fact": 0.0, "plan": 0.0, "monthly": [0.0] * 12, "fkv": None})
                    p["name"] = r["COD_CONS_PK_NAME"]
                    py["monthly"][m - 1] = float(r["DONE_PERIOD_AMT"] or 0)
                    if m == lm:
                        py["fact"] = float(r["DONE_PERIOD_AMT"] or 0)
                        py["plan"] = float(r["PLAN_CORR_YEAR_AMT"] or 0)
                    fc, fn = fk_of(c, y)
                    py["fkv"] = [fc, fn]
    for ag in progs.values():
        for p in ag.values():
            for y, py in p["years"].items():
                cum = py["monthly"]
                py["monthly"] = [round(cum[i] - (cum[i - 1] if i else 0), 2) if i < last_month[int(y)] else 0 for i in range(12)]
                py["fact"] = round(py["fact"], 2); py["plan"] = round(py["plan"], 2)

    # 2. Усі платежі Є-Data за програмами відомств
    jobs = []
    for y in a.years:
        codes = sorted({c for ag in progs.values() for c, p in ag.items() if str(y) in p["years"]})
        d = date(y, 1, 1)
        while d.year == y and d < today:
            # робочі дні — запит на кожну програму; вихідні — один запит «усі платежі за день» (Казначейство платить і в суботу)
            jobs += [("*", d.isoformat())] if d.weekday() >= 5 else [(c, d.isoformat()) for c in codes]
            d += timedelta(days=1)
    print(f"Програм: {sum(len(v) for v in progs.values())}; запитів до Є-Data: {len(jobs)}", file=sys.stderr, flush=True)

    codes_by_year = {y: {c for ag in progs.values() for c, p in ag.items() if str(y) in p["years"]} for y in a.years}

    def work(k, day):
        cache = os.path.join(a.cache_dir, f"{'ALL' if k == '*' else k}_{day}.json")
        if os.path.exists(cache) and day < fresh_from:
            return json.load(open(cache, encoding="utf-8"))
        data = http_json(f"{EDATA}?startdate={day}&enddate={day}" + ("" if k == "*" else f"&kpk={k}"))
        if isinstance(data, dict):
            raise RuntimeError(f"{k} {day}: {data.get('errorMessage')}")
        if data and not {"payment_details", "recipt_name", "kekv", "amount", "budgetCode"} <= set(data[0]):
            raise SystemExit("ЗУПИНКА: Є-Data змінила формат відповіді")
        rows = [{f: x.get(f) for f in KEEP} for x in data if str(x.get("budgetCode") or "") == STATE_BUDGET
                and (k != "*" or str(x.get("kpk") or "") in codes_by_year[int(day[:4])])]
        json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return rows

    txs, errors, done = [], [], 0
    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(work, k, d) for k, d in jobs]
        for f in as_completed(futs):
            done += 1
            try:
                txs.extend(f.result())
            except Exception as e:  # noqa
                if type(e).__name__ == "Blocked":  # портал обмежив доступ: зупиняємось, а не тиснемо далі
                    print(str(e), file=sys.stderr)
                    ex.shutdown(wait=False, cancel_futures=True)
                    sys.exit(3)
                errors.append(str(e))
            if done % 2000 == 0:
                print(f"  {done}/{len(jobs)}", file=sys.stderr, flush=True)
    if len(errors) > 0.02 * max(1, len(jobs)):
        print(f"Забагато помилок ({len(errors)}): {errors[:3]}", file=sys.stderr)
        sys.exit(1)
    seen, uniq = set(), []
    for t in txs:
        if t["id"] not in seen:
            seen.add(t["id"]); uniq.append(t)

    # 3. Агрегація
    out_ag, check = [], []
    for ag in AGENCIES:
        ts = [t for t in uniq if str(t.get("kpk") or "").startswith(prefix_of(ag, t["trans_date"][:4]))]
        econ = defaultdict(lambda: defaultdict(float))
        recips = {}
        payers = {}
        by_prog = defaultdict(lambda: defaultdict(float))
        for t in ts:
            y, amt = t["trans_date"][:4], float(t["amount"] or 0)
            k = str(t.get("kekv") or "")
            econ[y][k] += amt
            by_prog[y][str(t.get("kpk"))] += amt
            if int(t["trans_date"][5:7]) <= last_month.get(int(y), 12):
                by_prog[y + "L"][str(t.get("kpk"))] += amt  # для звірки за ті самі місяці, що є у звіті
            re_ = str(t.get("recipt_edrpou") or "").strip()
            rk = re_ if re_.strip("0").isdigit() else "name:" + re.sub(r"\s+", " ", t.get("recipt_name") or "").strip()
            r = recips.setdefault(rk, {"key": rk, "name": re.sub(r"\s+", " ", t.get("recipt_name") or "").strip(), "years": defaultdict(float), "n": 0})
            r["years"][y] += amt; r["n"] += 1
            pe = str(t.get("payer_edrpou") or "")
            p = payers.setdefault(pe, {"edrpou": pe, "name": t.get("payer_name"), "years": defaultdict(float)})
            p["years"][y] += amt
        for y in a.years:
            ys = str(y)
            for c, p in progs[ag["id"]].items():
                py = p["years"].get(ys)
                if not py or py["fact"] < 1e6:
                    continue
                paid = by_prog[ys + "L"].get(c, 0.0)
                check.append({"agency": ag["id"], "year": ys, "kpk": c, "fact": py["fact"], "edata": round(paid, 2),
                              "coverage": round(paid / py["fact"], 4) if py["fact"] else None})
        pay = sorted(([t["trans_date"][:10], re.sub(r"\s+", " ", t.get("recipt_name") or "").strip(), round(float(t["amount"] or 0), 2),
                       str(t.get("kekv") or ""), str(t.get("kpk") or ""), t.get("payer_name"),
                       re.sub(r"^[*0-9/;,\s]*(\d{7}[;,]\s*\d{4}[;,]?)?\s*", "", t.get("payment_details") or "")[:200],
                       t.get("id"), t.get("payer_edrpou") or "", t.get("recipt_edrpou") or ""] for t in ts),
                     key=lambda x: x[0], reverse=True)
        json.dump({"agency": ag["id"], "paymentsTotal": len(pay), "payments": pay[:5000]},
                  open(os.path.join(a.details_dir, ag["id"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        fun = defaultdict(lambda: defaultdict(float))
        for p in progs[ag["id"]].values():
            for y, py in p["years"].items():
                if py["fkv"] and py["fkv"][0]:
                    fun[y][f'{py["fkv"][0]} {py["fkv"][1] or ""}'.strip()] += py["fact"]
        out_ag.append({
            **ag,
            "programs": sorted(progs[ag["id"]].values(), key=lambda p: -max((v["fact"] for v in p["years"].values()), default=0)),
            "functional": {y: {k: round(v, 2) for k, v in d.items()} for y, d in fun.items()},
            "economic": {y: sorted([[k, kekv_names.get(k, ""), round(v, 2)] for k, v in d.items()], key=lambda x: -x[2]) for y, d in econ.items()},
            "payers": sorted([{"edrpou": p["edrpou"], "name": p["name"], "years": {y: round(v, 2) for y, v in p["years"].items()}}
                              for p in payers.values()], key=lambda p: -sum(p["years"].values()))[:40],
            "recipients": sorted([{"key": r["key"], "name": r["name"], "n": r["n"], "years": {y: round(v, 2) for y, v in r["years"].items()}}
                                  for r in recips.values()], key=lambda r: -sum(r["years"].values()))[:150],
            "paymentsTotal": len(pay),
        })
    out = {"source": "«Відкритий бюджет» (програми, звіт Казначейства) і Є-Data (платежі)",
           "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "years": a.years, "lastMonth": {str(y): m for y, m in last_month.items()},
           "agencies": out_ag, "check": check, "errors": len(errors)}
    tmp = a.out + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.out)
    for c in check:
        print(f"  {c['agency']:9} {c['year']} {c['kpk']} касово {c['fact']/1e6:9.1f} млн; Є-Data {c['coverage']*100 if c['coverage'] is not None else 0:6.1f}%", file=sys.stderr)


if __name__ == "__main__":
    main()
