"""Довідник «ЄДРПОУ розпорядника → код місцевого бюджету» з уже завантажених казначейських даних (кеш оплати
висвітлення, обидва формати). Потрібен, щоб показувати договори Prozorro органів влади в картці громади.
Запуск: python edrpou_budget.py --out ../widget/data/edrpou-budget.json"""
import argparse, collections, glob, json

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="../widget/data/edrpou-budget.json")
a = ap.parse_args()
m = collections.defaultdict(collections.Counter)
for f in glob.glob(".cache/coverage/*.json") + glob.glob(".cache/coverage-verified/*.json"):
    try:
        rows = json.load(open(f, encoding="utf-8"))
    except Exception:  # noqa
        continue
    if isinstance(rows, dict):
        rows = rows.get("rows") or []
    for r in rows:
        e, b = (r.get("payer_edrpou") or "").strip(), str(r.get("budgetCode") or "")
        if e.isdigit() and b and not b.startswith("99"):
            m[e][b] += 1
try:
    old = json.load(open(a.out, encoding="utf-8"))
except Exception:  # noqa
    old = {}
out = {**old, **{e: c.most_common(1)[0][0] for e, c in m.items()}}
json.dump(out, open(a.out, "w", encoding="utf-8"), separators=(",", ":"))
print(f"Розпорядників: {len(out)}")
