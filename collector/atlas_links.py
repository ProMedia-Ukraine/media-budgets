#!/usr/bin/env python3
"""
Посилання на Атлас медіа. Реєстр (registry.json) зберігає медіа за номерами ліцензій/записів Нацради
(L10-02034 тощо), а картки в Атласі мають власні ідентифікатори (atlas-…), і кілька записів реєстру
однієї компанії зведено в ОДНУ картку. Офіційна відповідність — media-directory.json Атласу.

  remap(entries)  → список {id, name, city, url} без дублікатів, лише для карток, що існують
  python atlas_links.py --data ../widget/data   переписує посилання в уже зібраних файлах
"""
import argparse, re
import json
import os
import sys
import urllib.request

DIRECTORY = "https://atlas.promedia.report/data/media-directory.json"
_map = None


def directory():
    global _map
    if _map is None:
        req = urllib.request.Request(DIRECTORY, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
        items = json.loads(urllib.request.urlopen(req, timeout=180).read())
        _map = {}
        for it in items:
            if it.get("status", "approved") != "approved":
                continue
            card = {"id": it["id"], "name": it.get("name"), "city": it.get("city"), "url": it.get("url") or "https://atlas.promedia.report/media/" + it["id"]}
            for rid in it.get("registryIds") or []:
                _map[rid] = card
            _map[it["id"]] = card
    return _map


# У деяких картках Атласу як назва стоїть опис логотипа з ліцензії Нацради («стилізована літера "Р"…»).
# Такий текст не показуємо як назву медіа (фактчек GPT-6, 20.12.2026); інтерфейс підпише картку нейтрально.
LOGO_DESC = re.compile(r"(стилізован|зображенн|зображувальн|логотип|на тлі|шрифт|торговий знак|\bлітер[аи]\b|графічн|комбінован)", re.I)


def remap(entries):
    """Старі записи реєстру → картки Атласу; дублікати (одна картка на кілька ліцензій) прибираємо."""
    m, out, seen = directory(), [], set()
    for e in entries or []:
        card = m.get(e.get("id") if isinstance(e, dict) else e)
        if card and card["id"] not in seen:
            seen.add(card["id"])
            c = dict(card)
            if c.get("name") and LOGO_DESC.search(c["name"]):
                c["name"] = None
            out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    a = ap.parse_args()
    fixed = 0
    for f in ("recipients.json", "recipients-state.json"):
        p = os.path.join(a.data, f)
        if not os.path.exists(p):
            continue
        d = json.load(open(p, encoding="utf-8"))
        for o in d.get("orgs", []):
            if o.get("atlas"):
                o["atlas"] = remap(o["atlas"]); fixed += 1
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    p = os.path.join(a.data, "coverage-state.json")
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
        for r in d.get("recipients", []):
            if r.get("atlas"):
                c = remap([r["atlas"]])
                r["atlas"] = c[0] if c else None; fixed += 1
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Посилань на Атлас оновлено: {fixed}", file=sys.stderr)


if __name__ == "__main__":
    main()
