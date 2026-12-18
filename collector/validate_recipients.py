#!/usr/bin/env python3
"""
Перевірка даних «Хто отримує гроші» перед публікацією.

Звіряє суму казначейських платежів Є-Data за програмами 8410/8420 зі звітами бюджетів («Відкритий бюджет»)
за закриті місяці. Це незалежна перевірка в обидва боки: якщо збір платежів щось пропустив або API змінилося,
покриття різко впаде, і нові дані не потраплять на сайт.

  python validate_recipients.py --new ../widget/data/recipients.new.json --old ../widget/data/recipients.json \
      --media ../widget/data/media.json --report ../recipients-report.md
"""
import argparse
import json
import sys
from collections import defaultdict

MIN_COVERAGE = 0.90      # платежі мають покривати щонайменше 90% видатків за звітами (за закриті місяці)
MAX_COVERAGE = 1.10      # і не перевищувати їх більш ніж на 10% (подвійний облік)
ORG_DROP_LIMIT = 0.20    # кількість організацій не може впасти більш ніж на 20%


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", required=True)
    ap.add_argument("--old")
    ap.add_argument("--media", required=True)
    ap.add_argument("--report", default="recipients-report.md")
    ap.add_argument("--state", action="store_true", help="--media вказує на state.json (держбюджет)")
    a = ap.parse_args()
    new = json.load(open(a.new, encoding="utf-8"))
    media = json.load(open(a.media, encoding="utf-8"))
    if a.state:
        media = {"lastMonth": media["lastMonth"],
                 "budgets": [{"code": p["code"], "region": "Державний бюджет", "years": {y: {"monthly": v["monthly"]} for y, v in p["years"].items()}} for p in media["programs"]]}
    import os
    old = json.load(open(a.old, encoding="utf-8")) if a.old and os.path.exists(a.old) else None
    errors, warnings, info = [], [], []

    last = {y: int(m) for y, m in media["lastMonth"].items()}
    # покриття по роках: беремо лише місяці, які вже є у звітах бюджетів
    for y, L in sorted(last.items()):
        ob = sum(sum(b["years"][y]["monthly"][:L]) for b in media["budgets"] if y in b["years"])
        ed = sum(sum(o["years"][y]["monthly"][:L]) for o in new["orgs"] if y in o["years"])
        if not ed:
            continue
        cov = ed / ob if ob else 0
        info.append(f"{y} (січень–{L}): звіти бюджетів {ob / 1e6:,.1f} млн, платежі Є-Data {ed / 1e6:,.1f} млн, покриття {cov:.1%}")
        if cov < MIN_COVERAGE:
            errors.append(f"{y}: платежі покривають лише {cov:.1%} видатків (мінімум {MIN_COVERAGE:.0%}) — збір щось пропустив.")
        elif cov > MAX_COVERAGE:
            errors.append(f"{y}: платежі перевищують видатки ({cov:.1%}) — можливий подвійний облік.")

    # регіони з низьким покриттям — попередження
    region_of = {b["code"]: b["region"] for b in media["budgets"]}
    ed_years = {y for o in new["orgs"] for y in o["years"]}
    reg = defaultdict(lambda: [0.0, 0.0])
    for c in new.get("check", []):
        y = c["year"]
        if y in ed_years and y in last and int(last[y]) >= 12 and c["budget"] in region_of:
            r = reg[(y, region_of[c["budget"]])]
            r[0] += c["openbudget"]; r[1] += c["edata"]
    for (y, r), (ob, ed) in sorted(reg.items()):
        if ob > 1e6 and ed / ob < 0.8:
            warnings.append(f"{y}, {r}: платежі покривають {ed / ob:.0%} видатків ({ed / 1e6:,.1f} з {ob / 1e6:,.1f} млн).")

    if old:
        on, nn = len(old["orgs"]), len(new["orgs"])
        info.append(f"Організацій: {on} → {nn}")
        if on and (nn - on) / on < -ORG_DROP_LIMIT:
            errors.append(f"Кількість організацій впала з {on} до {nn}.")

    lines = ["# Перевірка даних «Хто отримує гроші»", "",
             "**Результат: " + ("❌ дані НЕ опубліковано" if errors else "✅ дані перевірено") + "**", "",
             "## Підсумки", *[f"- {x}" for x in info]]
    if errors:
        lines += ["", "## Помилки", *[f"- {x}" for x in errors]]
    if warnings:
        lines += ["", "## Попередження", *[f"- {x}" for x in warnings]]
    open(a.report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
