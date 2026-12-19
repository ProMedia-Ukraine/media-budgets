#!/usr/bin/env python3
"""
Перевірка даних про органи держвлади (coverage-state.json) і відомства (agencies.json) перед публікацією.

coverage-state:
  * збір охопив достатньо програм (≥100 на рік) і не мав помилок понад 2% (інакше скрипт зупинився б сам);
  * сума закритого року не впала більш як на 20% порівняно з попередньою версією.
agencies:
  * незалежна звірка: сума казначейських платежів Є-Data за програмами кожного відомства покриває
    85–115% касових видатків тих самих програм зі звіту Казначейства («Відкритий бюджет») за закритий рік;
  * у кожного відомства є програми й платежі.

  python validate_state_bodies.py --cov-new X --cov-old Y --ag-new A --ag-old B --report R
"""
import argparse
import json
import os
import sys


MIN_COVERAGE = 0.85   # платежі Є-Data мають покривати 85–115% касових видатків відомства за закритий рік
COV_DROP = 0.8        # сума закритого року не може впасти більш як на 20%
MIN_PROGRAMS = 100    # мінімум програм у переліку на рік


def ld(p):
    return json.load(open(p, encoding="utf-8")) if p and os.path.exists(p) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cov-new"); ap.add_argument("--cov-old")
    ap.add_argument("--ag-new"); ap.add_argument("--ag-old")
    ap.add_argument("--report", default="state-bodies-report.md")
    ap.add_argument("--min-coverage", type=float, default=MIN_COVERAGE)
    a = ap.parse_args()
    lines, bad = ["## Органи держвлади й відомства"], False

    cn, co = ld(a.cov_new), ld(a.cov_old)
    if cn:
        closed = str(max(int(y) for y in cn["years"]) - 1)
        tot = lambda d: sum(r["years"].get(closed, {}).get("total", 0) for r in d["recipients"])
        np = {y: len(p) for y, p in cn["programs"].items()}
        lines.append(f"- Платежі органів влади медіа: {closed} — {tot(cn)/1e6:,.1f} млн грн; отримувачів {len(cn['recipients'])}; програм {np}; помилок запитів {cn.get('errors', 0)}")
        if any(v < MIN_PROGRAMS for v in np.values()):
            lines.append("- ❌ замало програм у переліку — схоже, змінився довідник програм"); bad = True
        if co and tot(co) and tot(cn) < COV_DROP * tot(co):
            lines.append(f"- ❌ сума за {closed} впала з {tot(co)/1e6:,.1f} до {tot(cn)/1e6:,.1f} млн — збір щось пропустив"); bad = True

    an = ld(a.ag_new)
    if an:
        closed = str(max(int(y) for y in an["years"]) - 1)
        for ag in an["agencies"]:
            chk = [c for c in an["check"] if c["agency"] == ag["id"] and c["year"] == closed]
            fact = sum(c["fact"] for c in chk)
            paid = sum(c["edata"] for c in chk)
            cov = paid / fact if fact else None
            mark = "✅" if cov is not None and a.min_coverage <= cov <= 2 - a.min_coverage else "❌"
            lines.append(f"- {mark} {ag['name']}: {closed} касово {fact/1e6:,.1f} млн, у Є-Data {paid/1e6:,.1f} млн"
                         + (f" ({cov*100:.1f}%)" if cov is not None else "") + f"; програм {len(ag['programs'])}, платежів {ag['paymentsTotal']}")
            if mark == "❌" or not ag["programs"] or not ag["paymentsTotal"]:
                bad = True
    open(a.report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
