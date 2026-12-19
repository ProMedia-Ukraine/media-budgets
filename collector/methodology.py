#!/usr/bin/env python3
"""
Збирає ВСІ числа й переліки для сторінки «Методологія» безпосередньо з коду (константи перевірок, переліки кодів,
слова-винятки) і з опублікованих даних (кількість бюджетів, покриття, результати контролю якості).
Текст методології лише посилається на ці значення, тому опис не може розійтися з тим, як інструмент працює насправді.

  python methodology.py --data ../widget/data --out ../widget/data/methodology.json
"""
import argparse
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V  # noqa: E402
import validate_recipients as VR  # noqa: E402
import validate_state_bodies as VS  # noqa: E402
import coverage as C  # noqa: E402
import state_coverage as SC  # noqa: E402
import agencies as AG  # noqa: E402
import prozorro as PZ  # noqa: E402
import signals as S  # noqa: E402
import qa as Q  # noqa: E402

DK021 = "https://raw.githubusercontent.com/ProzorroUKR/standards/master/classifiers/dk021_uk.json"


def terms(rx):
    """Дослівний перелік варіантів із регулярного виразу (для прозорості правил відбору)."""
    src = rx.pattern
    src = re.sub(r"\\b|\\w\*|\\w|\\s\*|\\s\?|\\s|\\.|\?|\*|\+|\^|\$", "", src)
    src = src.replace("(", "|").replace(")", "|").replace("[", "").replace("]", "")
    out = []
    for t in src.split("|"):
        t = t.strip()
        if len(t) >= 2 and t not in out:
            out.append(t)
    return out


def ld(p):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    ap.add_argument("--out", default="../widget/data/methodology.json")
    a = ap.parse_args()
    D = a.data
    try:
        dk = json.loads(urllib.request.urlopen(urllib.request.Request(DK021, headers={"User-Agent": "ProMedia"}), timeout=60).read())
    except Exception:  # noqa
        dk = {}
    media, state, rec, cov, covs, ag, pz, sg, qa = (ld(f"{D}/{f}") for f in
        ("media.json", "state.json", "recipients.json", "coverage.json", "coverage-state.json", "agencies.json", "prozorro.json", "signals.json", "qa.json"))
    reg = ld("qa/regression.json") or {}
    gold = [json.loads(x) for x in open("qa/gold.jsonl", encoding="utf-8")] if os.path.exists("qa/gold.jsonl") else []

    m = {
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": {
            "localBudgetsChecked": (media or {}).get("budgetsChecked"),
            "localBudgetsWithSpending": len((media or {}).get("budgets", [])),
            "localYears": (media or {}).get("years"),
            "localLastMonth": (media or {}).get("lastMonth"),
            "localGeneratedAt": (media or {}).get("generatedAt"),
            "statePrograms": len((state or {}).get("programs", [])),
            "recipientsOrgs": len((rec or {}).get("orgs", [])),
            "coverageRecipients": len((cov or {}).get("recipients", [])),
            "stateCoverageRecipients": len((covs or {}).get("recipients", [])),
            "stateCoveragePrograms": {y: len(p) for y, p in ((covs or {}).get("programs") or {}).items()},
            "prozorroContracts": len((pz or {}).get("contracts", [])),
            "prozorroExcluded": (pz or {}).get("excluded"),
            "prozorroNonMedia": sum(1 for r in (pz or {}).get("contracts", []) if len(r) > 11 and not r[11]),
            "signals": len((sg or {}).get("signals", [])),
        },
        "validate": {
            "independentTolerance": V.INDEPENDENT_TOLERANCE, "structureTolerance": V.STRUCTURE_TOLERANCE,
            "pastYearTolerance": V.PAST_YEAR_TOLERANCE, "regionPastTolerance": V.REGION_PAST_TOLERANCE,
            "currentYearDrop": V.CURRENT_YEAR_DROP, "budgetsDropLimit": V.BUDGETS_DROP_LIMIT, "minBudgetsChecked": V.MIN_BUDGETS_CHECKED,
            "recipientsMinCoverage": VR.MIN_COVERAGE, "recipientsMaxCoverage": VR.MAX_COVERAGE,
            "agenciesMinCoverage": VS.MIN_COVERAGE, "stateCoverageDrop": round(1 - VS.COV_DROP, 2), "stateMinPrograms": VS.MIN_PROGRAMS,
        },
        "qa": {"sample": Q.SAMPLE, "days": Q.DAYS, "minPrecision": Q.MIN_PRECISION,
               "regressionCases": len(reg.get("is_gov", [])) + len(reg.get("state_classify", [])),
               "goldItems": len(gold), "goldConfirmed": bool(gold) and all(g.get("confirmed") for g in gold)},
        "rules": {
            "localCoverageKpk": C.KPKS,
            "kekv": ["2240", "2210", "2282"],
            "patterns": {
                "Явні медійні слова в призначенні платежу": C.STRONG.pattern,
                "Виробництво контенту на замовлення": SC.CONTENT.pattern,
                "Отримувач схожий на медіа": C.MEDIA_RECIP.pattern,
                "Слова-винятки (не медійні послуги)": C.EXCLUDE.pattern,
                "Додаткові винятки для органів держвлади": SC.EXCLUDE_STATE.pattern,
                "Отримувач — орган влади (не медіа)": C.GOV.pattern,
                "Prozorro: предмети, які не є медійними послугами": PZ.EXCLUDE.pattern,
                "Prozorro: реклама й PR вважаються медійними, лише якщо предмет містить": PZ.MEDIA_TITLE.pattern + " або " + PZ.MEDIA_ABBR.pattern,
                "Prozorro: попри код — не медіа (вакансії, наліпки, SEO, водопостачання тощо)": PZ.NONMEDIA_TITLE.pattern,
            },
            "stateBudgetCode": SC.STATE_BUDGET,
            "agencies": [{"id": x["id"], "name": x["name"], "prefix": x["prefix"], "prefixFrom": x.get("prefixFrom") or {}} for x in AG.AGENCIES],
            "prozorroGroups": {g: {"name": PZ.GROUP_NAMES[g], "cpv": [[c, dk.get(c, "")] for c in cs]} for g, cs in PZ.CPV.items()},
            "buyerTypes": [t for t, _ in PZ.BUYER_TYPES],
        },
        "signals": {k: getattr(S, k) for k in ("YOY_CHANGE", "CONCENTRATION", "DECEMBER_SHARE", "DECEMBER_MIN", "PLAN_LOW", "PLAN_HIGH",
                                               "TENDER", "SPLIT_LOW", "SPLIT_COUNT", "SPLIT_DAYS", "SPLIT_CONTRACTS",
                                               "PERSON_SPECIAL", "PERSON_ANY", "MIN_BUDGET", "MIN_PAY")},
        "results": {},
    }
    if rec and rec.get("check") and media:
        lm = {int(k): v for k, v in media["lastMonth"].items()}
        bud = {b["code"]: b for b in media["budgets"]}
        agg = {}
        for c in rec["check"]:
            y = int(c["year"])
            if "edataMonthly" not in c or y not in lm or c["budget"] not in bud:
                continue
            ob = sum((bud[c["budget"]]["years"].get(c["year"]) or {}).get("monthly", [])[:lm[y]])
            ed = sum(c["edataMonthly"][:lm[y]])
            r = agg.setdefault(c["year"], [0.0, 0.0])
            r[0] += ob; r[1] += ed
        m["results"]["localEdataCoverage"] = {y: round(v[1] / v[0], 4) for y, v in agg.items() if v[0]}
    if ag:
        out = {}
        for x in ag["agencies"]:
            for y in sorted({c["year"] for c in ag["check"]}):
                ch = [c for c in ag["check"] if c["agency"] == x["id"] and c["year"] == y]
                f, e = sum(c["fact"] for c in ch), sum(c["edata"] for c in ch)
                if f:
                    out.setdefault(x["id"], {})[y] = round(e / f, 4)
        m["results"]["agenciesEdataCoverage"] = out
    if qa:
        m["results"]["qa"] = {k: qa.get(k) for k in ("generatedAt", "problems")}
        if qa.get("recheck"):
            m["results"]["qa"]["recheck"] = {k: qa["recheck"].get(k) for k in ("checked", "ok", "retried")}
    import factcheck_sample as FS, factcheck_compare as FC
    fc = {"n": sum(FS.TYPES.values()), "types": len(FS.TYPES), "minConfirmed": FC.MIN_CONFIRMED,
          "maxUnverifiable": FC.MAX_UNVERIFIABLE, "minMediaFit": FC.MIN_MEDIA_FIT, "result": None}
    rp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qa", "factcheck", "result.json")
    if os.path.exists(rp):
        r = json.load(open(rp, encoding="utf-8"))
        fc["result"] = {k: r.get(k) for k in ("seed", "n", "answered", "confirmedShare", "unverifiableShare", "mediaFitShare", "passed", "model")}
        fc["result"]["critical"] = len(r.get("critical", []))
    m["factcheck"] = fc
    json.dump(m, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"methodology.json: {len(json.dumps(m))} байт; правил: {len(m['rules']['patterns'])}; CPV: {sum(len(v['cpv']) for v in m['rules']['prozorroGroups'].values())}")


if __name__ == "__main__":
    main()
