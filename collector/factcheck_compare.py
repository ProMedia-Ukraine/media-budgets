"""Звіряє вердикти незалежного фактчекера з вибіркою й критеріями приймання (ТЗ: qa/factcheck/TZ.md).

Запуск: python factcheck_compare.py verdicts.jsonl [--sample qa/factcheck/sample.json]
Пише qa/factcheck/result.json; код виходу 0 — критерії виконано, 1 — ні.
"""
import argparse, json, os, sys
from collections import Counter, defaultdict

VERDICTS = {"confirmed", "discrepancy", "unverifiable", "wrong_claim_format"}
MIN_CONFIRMED = 0.97        # частка confirmed серед перевірених (без unverifiable)
MAX_UNVERIFIABLE = 0.15     # частка unverifiable від усієї вибірки
MIN_MEDIA_FIT = 0.90        # частка media_fit=yes серед yes/no для coverage_payment


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("verdicts")
    ap.add_argument("--sample", default="qa/factcheck/sample.json")
    ap.add_argument("--out", default="qa/factcheck/result.json")
    a = ap.parse_args()
    sample = json.load(open(a.sample, encoding="utf-8"))
    claims = {c["id"]: c for c in sample["claims"]}
    got, problems = {}, []
    for i, line in enumerate(open(a.verdicts, encoding="utf-8"), 1):
        line = line.strip()
        if not line:
            continue
        try:
            v = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"рядок {i}: не JSON")
            continue
        if v.get("id") not in claims:
            problems.append(f"рядок {i}: невідомий id {v.get('id')}")
        elif v.get("verdict") not in VERDICTS:
            problems.append(f"{v['id']}: невідомий вердикт {v.get('verdict')}")
        elif v["verdict"] != "unverifiable" and not v.get("evidence"):
            problems.append(f"{v['id']}: вердикт без доказу (evidence)")
        else:
            got[v["id"]] = v
    missing = sorted(set(claims) - set(got))
    cnt = Counter(v["verdict"] for v in got.values())
    by_type = defaultdict(Counter)
    for k, v in got.items():
        by_type[claims[k]["type"]][v["verdict"]] += 1
    checked = cnt["confirmed"] + cnt["discrepancy"] + cnt["wrong_claim_format"]
    conf = cnt["confirmed"] / checked if checked else 0
    unver = (cnt["unverifiable"] + len(missing)) / len(claims)
    critical = [k for k, v in got.items() if v["verdict"] == "discrepancy" and v.get("severity") == "critical"]
    fit = Counter(v.get("media_fit") for k, v in got.items() if claims[k]["type"] == "coverage_payment")
    fit_share = fit["yes"] / (fit["yes"] + fit["no"]) if fit["yes"] + fit["no"] else None
    checks = {
        f"частка confirmed ≥ {MIN_CONFIRMED:.0%}": conf >= MIN_CONFIRMED,
        "немає критичних розбіжностей": not critical,
        f"неперевірених ≤ {MAX_UNVERIFIABLE:.0%}": unver <= MAX_UNVERIFIABLE,
        f"медійних серед відібраних ≥ {MIN_MEDIA_FIT:.0%}": fit_share is None or fit_share >= MIN_MEDIA_FIT,
        "файл вердиктів без помилок формату": not problems,
    }
    res = {"seed": sample["seed"], "n": len(claims), "answered": len(got), "missing": missing,
           "counts": dict(cnt), "byType": {t: dict(c) for t, c in by_type.items()},
           "confirmedShare": round(conf, 4), "unverifiableShare": round(unver, 4),
           "mediaFit": dict(fit), "mediaFitShare": fit_share, "critical": critical,
           "discrepancies": [{"id": k, "type": claims[k]["type"], "statement": claims[k]["statement"],
                              "site": claims[k]["value"], "found": v.get("found_value"),
                              "severity": v.get("severity"), "evidence": v.get("evidence"), "note": v.get("note")}
                             for k, v in got.items() if v["verdict"] != "confirmed" or v.get("media_fit") == "no"],
           "problems": problems, "checks": checks, "passed": all(checks.values())}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, ok in checks.items():
        print(("✓ " if ok else "✗ ") + k)
    print(f"confirmed {conf:.1%} з {checked}; unverifiable {unver:.1%}; критичних {len(critical)}; media_fit {fit_share}")
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
