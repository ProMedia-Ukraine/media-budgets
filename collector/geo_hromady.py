#!/usr/bin/env python3
"""
Карта громад: межі 1469 територіальних громад і Києва з прив'язкою до кодів місцевих бюджетів.

Джерела:
  * межі й реєстр КАТОТТГ — github.com/alexbabintsev/ua-geo (реєстр Мінрозвитку + межі OpenStreetMap,
    © учасники OpenStreetMap, ліцензія ODbL);
  * довідник бюджетів — api.openbudget.gov.ua/items/BUDG (поле katottg кожного бюджету).

Бюджет громади зіставляємо з громадою за кодом КАТОТТГ (у довіднику це код громади або її центру);
бюджети районів у містах додаємо до міської громади. Обласні й районні бюджети території громади не мають
і на карту громад не потрапляють.

Межі змінюються рідко, тому скрипт запускаємо вручну, а не щомісяця:
  python geo_hromady.py --out ../widget/data/hromady.topo.json      (потрібен mapshaper: npm i -g mapshaper)
"""
import argparse
import csv
import gzip
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections import defaultdict

BOUNDARIES = "https://github.com/alexbabintsev/ua-geo/releases/latest/download/boundaries.geojson.gz"
REGISTER = "https://raw.githubusercontent.com/alexbabintsev/ua-geo/main/data/out/katottg.csv"
BUDG = "https://api.openbudget.gov.ua/items/BUDG"
KYIV_BUDGET = "2600000000"


def get(url, timeout=600):
    req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def stem(name):
    w = (name or "").split()[0].lower() if name else ""
    for suf in ("ської", "цької", "зької", "ська", "цька", "зька"):
        if w.endswith(suf):
            return w[: -len(suf)]
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--media", default="../widget/data/media.json")
    ap.add_argument("--out", default="../widget/data/hromady.topo.json")
    ap.add_argument("--simplify", default="4%")
    a = ap.parse_args()

    media = json.load(open(a.media, encoding="utf-8"))
    codes = {b["code"]: b for b in media["budgets"]}
    for c, n, r, k in media.get("noSpend", []):
        codes[c] = {"code": c, "name": n, "region": r, "kind": k}
    raw = json.loads(get(BUDG))
    latest = {}
    for x in sorted(raw, key=lambda x: x.get("beginDate") or ""):
        if x.get("details") != 1 or (x.get("endDate") and x["endDate"] < "2024-01-01"):
            continue
        latest[x["codebudg"]] = x
    place = {r["code"]: r for r in csv.DictReader(io.StringIO(get(REGISTER).decode("utf-8")))}

    feats = []
    with gzip.open(io.BytesIO(get(BOUNDARIES)), "rt", encoding="utf-8") as f:
        for line in f:
            line = line.strip().lstrip(",").rstrip(",")
            if not line.startswith('{"type": "Feature"'):
                continue
            ft = json.loads(line)
            p = ft["properties"]
            if p.get("category") == "H" or (p.get("category") == "K" and "Київ" in (p.get("name") or "") and "Севастоп" not in p.get("name", "")):
                feats.append(ft)
    by_stem = defaultdict(list)
    for ft in feats:
        by_stem[stem(ft["properties"]["name"])].append(ft["properties"]["code"])

    h2b, missing = defaultdict(list), []
    for c, b in codes.items():
        if b["kind"] == "обласний":
            continue
        if c == KYIV_BUDGET:
            kyiv = next((ft["properties"]["code"] for ft in feats if ft["properties"].get("category") == "K"), None)
            if kyiv:
                h2b[kyiv].append(c)
            continue
        p = place.get((latest.get(c) or {}).get("katottg") or "")
        if b["kind"] == "районний" and (not p or p.get("level") != "5"):
            continue  # районні бюджети не мають території громади
        if p and p.get("hromada_code"):
            h2b[p["hromada_code"]].append(c)
            continue
        cand = by_stem.get(stem(b["name"].replace("Бюджет ", "")), [])
        kt = (latest.get(c) or {}).get("katottg") or ""
        if len(cand) > 1 and kt:
            cand = [h for h in cand if h[:4] == kt[:4]]  # однойменні громади в різних областях
        if len(cand) == 1:
            h2b[cand[0]].append(c)
        else:
            missing.append((c, b["name"]))
    if len(missing) > 5:
        raise SystemExit(f"ЗУПИНКА: не зіставлено {len(missing)} бюджетів громад: {missing[:5]}")
    for ft in feats:
        p = ft["properties"]
        ft["properties"] = {"k": p["code"], "n": p["name"],
                            "b": ",".join(sorted(h2b.get(p["code"], []), key=lambda c: (codes[c]["kind"] != "громада", c)))}
    without = [ft["properties"]["n"] for ft in feats if not ft["properties"]["b"]]
    print(f"Громад на карті: {len(feats)}; без бюджету: {without}; не зіставлено бюджетів: {missing}", file=sys.stderr)
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "h.geojson")
        json.dump({"type": "FeatureCollection", "features": feats}, open(src, "w", encoding="utf-8"), ensure_ascii=False)
        subprocess.run(["mapshaper", src, "-simplify", a.simplify, "keep-shapes", "-rename-layers", "hromady",
                        "-o", "format=topojson", "quantization=1e5", a.out], check=True)


if __name__ == "__main__":
    main()
