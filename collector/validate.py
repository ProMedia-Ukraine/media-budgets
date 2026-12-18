#!/usr/bin/env python3
"""
Перевірка свіжозібраних даних перед публікацією.

Порівнює новий файл із попереднім (тим, що зараз на сайті) і перевіряє внутрішню узгодженість.
Якщо знайдено помилку — завершується з кодом 1, і сайт залишається зі старими даними.
Попередження не зупиняють публікацію, але потрапляють у звіт.

Запуск:
  python validate.py --new ../widget/data/media.new.json --old ../widget/data/media.json --report report.md
"""
import argparse
import csv
import io
import json
import sys
import urllib.request
from collections import defaultdict

# Пороги. Змінюйте свідомо: це те, що вважається «підозрілим».
PAST_YEAR_TOLERANCE = 0.02     # закриті роки: загальна сума не може змінитися більш ніж на 2%
REGION_PAST_TOLERANCE = 0.10   # закриті роки: сума області — не більш ніж на 10%
BUDGETS_DROP_LIMIT = 0.15      # кількість бюджетів із видатками не може впасти більш ніж на 15%
CURRENT_YEAR_DROP = 0.01       # поточний рік: сума за ті самі місяці не може зменшитися більш ніж на 1%
STRUCTURE_TOLERANCE = 0.01     # програми й КЕКВ мають у сумі давати факт (±1%)
MIN_BUDGETS_CHECKED = 1400     # у довіднику має бути щонайменше стільки бюджетів
INDEPENDENT_TOLERANCE = 0.005  # розбіжність із незалежним звітом Казначейства — не більше 0,5%

API = "https://api.openbudget.gov.ua"


def treasury_totals(year):
    """Незалежне джерело: зведений звіт про виконання місцевих бюджетів (generalData, BUDG_TYP=M).
    Казначейство рахує його окремо від звітів кожного бюджету, тож він не залежить від нашого підсумовування.
    Повертає {місяць: накопичена сума} за ФКВ 0830, загальний і спеціальний фонди разом."""
    url = f"{API}/api/public/generalData?budgetItem=EXPENSES&classificationType=FUNCTIONAL&year={year}"
    req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        text = r.read().decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    need = {"REP_PERIOD", "BUDG_TYP", "FUND_TYP", "COD_CONS_FK", "DONE_PERIOD_AMT"}
    if not need <= set(reader.fieldnames or []):
        raise RuntimeError(f"generalData {year}: немає колонок {sorted(need - set(reader.fieldnames or []))}")
    out = {}
    for row in reader:
        if row["BUDG_TYP"] == "M" and row["FUND_TYP"] == "T" and row["COD_CONS_FK"] == "0830":
            out[int(row["REP_PERIOD"][:2])] = float(row["DONE_PERIOD_AMT"] or 0)
    return out


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def totals(d):
    """Сума по роках і по (рік, область) за всі місяці та за перші N місяців."""
    by_year = defaultdict(float)
    by_region = defaultdict(float)
    for b in d["budgets"]:
        for y, s in b["years"].items():
            v = sum(s["monthly"])
            by_year[y] += v
            by_region[(y, b["region"])] += v
    return by_year, by_region


def sum_upto(d, year, months):
    t = 0.0
    for b in d["budgets"]:
        s = b["years"].get(year)
        if s:
            t += sum(s["monthly"][:months])
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", required=True)
    ap.add_argument("--old")
    ap.add_argument("--report", default="validation-report.md")
    ap.add_argument("--offline", action="store_true", help="без звірки з Казначейством (для тестів)")
    args = ap.parse_args()

    new = load(args.new)
    old = load(args.old) if args.old else None
    errors, warnings, info = [], [], []
    verified = []

    # 1. Повнота збору
    if new.get("budgetsChecked", 0) < MIN_BUDGETS_CHECKED:
        errors.append(f"Перевірено лише {new.get('budgetsChecked')} бюджетів (очікується ≥ {MIN_BUDGETS_CHECKED}): довідник завантажився не повністю.")
    if new.get("errors", 0) > 0:
        warnings.append(f"Під час збору {new['errors']} запитів до API завершилися помилкою.")
    if not new["budgets"]:
        errors.append("У новому файлі немає жодного бюджету з видатками.")

    # 2. Внутрішня узгодженість кожного бюджету
    bad_struct, negatives = [], []
    for b in new["budgets"]:
        for y, s in b["years"].items():
            fact = s["fact"]
            msum = sum(s["monthly"])
            if abs(msum - fact) > max(1.0, abs(fact) * STRUCTURE_TOLERANCE):
                bad_struct.append(f"{b['name']} {y}: сума місяців {msum:,.0f} ≠ факт {fact:,.0f}")
            psum = sum(s.get("programs", {}).values())
            if fact and abs(psum - fact) > max(1.0, abs(fact) * STRUCTURE_TOLERANCE):
                bad_struct.append(f"{b['name']} {y}: сума програм {psum:,.0f} ≠ факт {fact:,.0f}")
            esum = sum(s.get("econ", {}).values())
            if esum and fact and abs(esum - fact) > max(1.0, abs(fact) * STRUCTURE_TOLERANCE):
                warnings.append(f"{b['name']} {y}: сума КЕКВ {esum:,.0f} ≠ факт {fact:,.0f}")
            if fact < 0:
                bad_struct.append(f"{b['name']} {y}: від'ємний факт {fact:,.0f}")
            neg = [i + 1 for i, v in enumerate(s["monthly"]) if v < -1000]
            if neg:
                negatives.append(f"{b['name']} {y}: від'ємні місяці {neg} (виправлення в звітності)")
    if bad_struct:
        errors.append("Неузгоджені дані в бюджетах:\n  - " + "\n  - ".join(bad_struct[:20]) + (f"\n  …і ще {len(bad_struct) - 20}" if len(bad_struct) > 20 else ""))
    if negatives:
        warnings.append("Від'ємні помісячні суми (так буває при коригуваннях, але варто глянути):\n  - " + "\n  - ".join(negatives[:15]))

    # 3. Дублікати кодів
    codes = [b["code"] for b in new["budgets"]] + [x[0] for x in new.get("noSpend", [])]
    dup = {c for c in codes if codes.count(c) > 1}
    if dup:
        errors.append(f"Повторювані коди бюджетів: {sorted(dup)[:10]}")

    # 4. Незалежний фактчек: звірка зі зведеним звітом Казначейства
    if not args.offline:
        for y in sorted(new["years"]):
            try:
                tre = treasury_totals(y)
            except Exception as e:  # noqa
                warnings.append(f"Незалежну звірку за {y} не виконано: {e}")
                continue
            if not tre:
                warnings.append(f"У зведеному звіті Казначейства немає даних за {y}.")
                continue
            last = int(new["lastMonth"].get(y, 0))
            if max(tre) != last:
                warnings.append(f"{y}: у зведеному звіті останній місяць {max(tre)}, у наших даних {last}.")
            bad_months = []
            for m in sorted(tre):
                if m > last:
                    continue
                ours = sum_upto(new, y, m)
                ref = tre[m]
                if ref and abs(ours - ref) / ref > INDEPENDENT_TOLERANCE:
                    bad_months.append(f"січень–{m}: наші {ours / 1e6:,.2f} млн, Казначейство {ref / 1e6:,.2f} млн ({(ours - ref) / ref:+.2%})")
            if bad_months:
                errors.append(f"{y}: розбіжність зі зведеним звітом Казначейства:\n  - " + "\n  - ".join(bad_months))
            else:
                m = min(last, max(tre))
                verified.append({"year": y, "throughMonth": m, "treasury": round(tre[m], 2)})
                info.append(f"{y}: звірено зі зведеним звітом Казначейства — збігається ({tre[m] / 1e6:,.2f} млн за січень–{m})")

    ny, nr = totals(new)
    for y in sorted(ny):
        info.append(f"{y}: {ny[y] / 1e6:,.1f} млн грн, останній місяць — {new['lastMonth'].get(y)}")

    # 5. Порівняння з попередньою версією
    if old:
        oy, orr = totals(old)
        current = max(new["years"])
        for y in sorted(set(oy) & set(ny)):
            o_last, n_last = int(old["lastMonth"].get(y, 0)), int(new["lastMonth"].get(y, 0))
            if n_last < o_last:
                errors.append(f"{y}: останній доступний місяць зменшився з {o_last} до {n_last}.")
            if o_last >= 12 and n_last >= 12:
                # закритий рік — майже не повинен змінюватися
                ch = (ny[y] - oy[y]) / oy[y] if oy[y] else 0
                if abs(ch) > PAST_YEAR_TOLERANCE:
                    errors.append(f"{y} (закритий рік): загальна сума змінилася на {ch:+.1%} ({oy[y] / 1e6:,.1f} → {ny[y] / 1e6:,.1f} млн).")
                elif abs(ch) > 0.001:
                    warnings.append(f"{y}: незначне уточнення суми {ch:+.2%}.")
                for (yy, reg), ov in orr.items():
                    if yy != y or ov < 1e6:
                        continue
                    nv = nr.get((yy, reg), 0)
                    rc = (nv - ov) / ov
                    if abs(rc) > REGION_PAST_TOLERANCE:
                        errors.append(f"{y}, {reg}: сума області змінилася на {rc:+.1%} ({ov / 1e6:,.1f} → {nv / 1e6:,.1f} млн).")
            else:
                # незакритий рік: за ті самі місяці сума не повинна падати
                m = min(o_last, n_last)
                o_s, n_s = sum_upto(old, y, m), sum_upto(new, y, m)
                if o_s and (n_s - o_s) / o_s < -CURRENT_YEAR_DROP:
                    errors.append(f"{y}: сума за січень–{m} міс. зменшилася на {(n_s - o_s) / o_s:+.1%} ({o_s / 1e6:,.1f} → {n_s / 1e6:,.1f} млн).")
        ob, nb = len(old["budgets"]), len(new["budgets"])
        if ob and (nb - ob) / ob < -BUDGETS_DROP_LIMIT:
            errors.append(f"Кількість бюджетів із видатками впала з {ob} до {nb}.")
        gone = {b["code"]: b["name"] for b in old["budgets"]} .keys() - {b["code"] for b in new["budgets"]}
        if gone:
            names = {b["code"]: b["name"] for b in old["budgets"]}
            warnings.append(f"Зникли {len(gone)} бюджетів, що раніше мали видатки: " + "; ".join(names[c] for c in list(gone)[:10]))
        info.append(f"Бюджетів із видатками: {ob} → {nb}")

    # Звіт
    lines = ["# Перевірка даних «Видатки місцевих бюджетів на медіа»", ""]
    lines.append("**Результат: " + ("❌ дані НЕ опубліковано" if errors else "✅ дані перевірено") + "**")
    lines += ["", "## Підсумки", *[f"- {x}" for x in info]]
    if errors:
        lines += ["", "## Помилки (зупиняють публікацію)", *[f"- {x}" for x in errors]]
    if warnings:
        lines += ["", "## Попередження", *[f"- {x}" for x in warnings]]
    with open(args.report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if not errors and verified and not args.offline:
        # позначка для сторінки: дані звірено з незалежним джерелом
        from datetime import datetime, timezone
        new["verification"] = {
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "Зведений звіт про виконання місцевих бюджетів (api.openbudget.gov.ua, generalData)",
            "years": verified,
        }
        with open(args.new, "w", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False, separators=(",", ":"))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
