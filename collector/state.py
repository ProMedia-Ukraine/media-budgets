#!/usr/bin/env python3
"""
Видатки державного бюджету на медіа (ФКВ 0830) за бюджетними програмами (КПКВК).

Джерела (api.openbudget.gov.ua):
  • generalData PROGRAM — виконання держбюджету за програмами, щомісячно (накопичувально);
  • довідник KPK + FKV — до якої функціональної класифікації належить кожна програма в кожному році;
  • generalData FUNCTIONAL — незалежна звірка: сума програм має дорівнювати рядку 0830 держбюджету.

  python state.py --years 2024 2025 2026 --out ../widget/data/state.json
"""
import argparse
import csv
import io
import json
import sys
import urllib.request
from datetime import datetime, timezone

API = "https://api.openbudget.gov.ua"
FK = "0830"
TOLERANCE = 0.005


def get(url, timeout=300):
    req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def rows(text, need):
    rd = csv.DictReader(io.StringIO(text), delimiter=";")
    missing = set(need) - set(rd.fieldnames or [])
    if missing:
        raise SystemExit(f"ЗУПИНКА: у відповіді API немає колонок {sorted(missing)} — формат змінився")
    return rd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--out", default="../widget/data/state.json")
    a = ap.parse_args()

    kpk = json.loads(get(f"{API}/items/KPK"))
    fkv = {x["id"]: x["code"] for x in json.loads(get(f"{API}/items/FKV"))}
    if not kpk or "idFkv" not in kpk[0]:
        raise SystemExit("ЗУПИНКА: довідник KPK змінив формат")

    def fk_of(code, y):
        for x in kpk:
            if x["code"] == code and (x.get("datefrom") or "0") <= f"{y}-12-31" and (x.get("dateto") or "9999") >= f"{y}-01-01":
                return fkv.get(x["idFkv"])
        return None

    programs, last_month, verification, errors = {}, {}, [], []
    for y in a.years:
        cum, plan, names = {}, {}, {}
        for r in rows(get(f"{API}/api/public/generalData?budgetItem=EXPENSES&classificationType=PROGRAM&year={y}"),
                      ["REP_PERIOD", "BUDG_TYP", "FUND_TYP", "COD_CONS_PK", "COD_CONS_PK_NAME", "PLAN_CORR_YEAR_AMT", "DONE_PERIOD_AMT"]):
            if r["BUDG_TYP"] != "D" or r["FUND_TYP"] != "T" or fk_of(r["COD_CONS_PK"], y) != FK:
                continue
            c, m = r["COD_CONS_PK"], int(r["REP_PERIOD"][:2])
            cum.setdefault(c, {})[m] = float(r["DONE_PERIOD_AMT"] or 0)
            plan.setdefault(c, {})[m] = float(r["PLAN_CORR_YEAR_AMT"] or 0)
            names[c] = r["COD_CONS_PK_NAME"].strip()
        if not cum:
            continue
        L = max(max(v) for v in cum.values())
        last_month[str(y)] = L
        for c, v in cum.items():
            monthly, prev = [], 0.0
            for m in range(1, L + 1):
                cur = v.get(m, prev)
                monthly.append(round(cur - prev, 2)); prev = cur
            p = programs.setdefault(c, {"code": c, "name": names[c], "years": {}})
            p["name"] = names[c]
            p["years"][str(y)] = {"fact": round(prev, 2), "plan": round(plan[c].get(L, 0), 2), "monthly": monthly, "name": names[c]}
        # незалежна звірка з рядком 0830 функціональної класифікації
        func = {}
        for r in rows(get(f"{API}/api/public/generalData?budgetItem=EXPENSES&classificationType=FUNCTIONAL&year={y}"),
                      ["REP_PERIOD", "BUDG_TYP", "FUND_TYP", "COD_CONS_FK", "DONE_PERIOD_AMT"]):
            if r["BUDG_TYP"] == "D" and r["FUND_TYP"] == "T" and r["COD_CONS_FK"] == FK:
                func[int(r["REP_PERIOD"][:2])] = float(r["DONE_PERIOD_AMT"] or 0)
        ours = sum(v.get(L, 0) for v in cum.values())
        ref = func.get(L, 0)
        if ref and abs(ours - ref) / ref > TOLERANCE:
            errors.append(f"{y}: сума програм {ours / 1e6:,.1f} млн ≠ рядок 0830 держбюджету {ref / 1e6:,.1f} млн")
        else:
            verification.append({"year": str(y), "throughMonth": L, "functional": round(ref, 2)})

    out = {
        "source": "api.openbudget.gov.ua — generalData (PROGRAM, FUNCTIONAL), довідники KPK і FKV; держбюджет, ФКВ 0830",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "years": [str(y) for y in a.years if str(y) in last_month],
        "lastMonth": last_month,
        "programs": sorted(programs.values(), key=lambda p: p["code"]),
        "verification": verification,
    }
    print("\n".join(f"{v['year']}: звірено з рядком 0830 ({v['functional'] / 1e6:,.1f} млн за січень–{v['throughMonth']})" for v in verification), file=sys.stderr)
    if errors:
        print("ПОМИЛКИ:\n  " + "\n  ".join(errors), file=sys.stderr)
        sys.exit(1)
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Програм: {len(programs)} -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
