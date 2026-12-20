"""Доповнює договори Prozorro кодом ЄДРПОУ замовника (buyerId) — щоб зіставляти з казначейськими платежами
й показувати договори в картці громади. Пошук Prozorro не віддає код, тож беремо його з картки закупівлі:
prozorro.gov.ua/api/tenders/<tenderID>/summary → procuringEntity. Кеш: .cache/prozorro/buyers.json.
Не швидше 1 запиту/с. Запуск: python prozorro_buyers.py --data ../widget/data [--types "Органи влади й місцевого самоврядування"] [--max 3000]"""
import argparse, json, os, sys, time, urllib.request

CACHE = ".cache/prozorro/buyers.json"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ProMedia media-budgets)"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())


def ident(summary):
    for path in (("procuringEntity",), ("data", "procuringEntity"), ("tender", "procuringEntity")):
        d = summary
        for k in path:
            d = d.get(k) if isinstance(d, dict) else None
        if isinstance(d, dict):
            i = (d.get("identifier") or {}).get("id") or d.get("edrpou") or d.get("code")
            if i:
                return str(i)
    tid = summary.get("id") or summary.get("_id") or (summary.get("data") or {}).get("id")
    if tid:
        t = get(f"https://public-api.prozorro.gov.ua/api/2.5/tenders/{tid}")["data"]
        time.sleep(1)
        return str(t["procuringEntity"]["identifier"]["id"])
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    ap.add_argument("--types", nargs="*", default=["Органи влади й місцевого самоврядування"])
    ap.add_argument("--max", type=int, default=5000)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    p = os.path.join(a.data, "prozorro.json")
    d = json.load(open(p, encoding="utf-8"))
    if "buyerId" not in d["fields"]:
        d["fields"].append("buyerId"); d["contracts"] = [r + [None] for r in d["contracts"]]
    F = {k: i for i, k in enumerate(d["fields"])}
    todo = sorted({r[F["tenderID"]] for r in d["contracts"] if r[F["media"]] and (not a.types or r[F["buyerType"]] in a.types)} - set(cache))
    print(f"Закупівель без коду замовника: {len(todo)}", file=sys.stderr)
    made = 0
    for tid in todo[: a.max]:
        try:
            cache[tid] = ident(get(f"https://prozorro.gov.ua/api/tenders/{tid}/summary"))
        except Exception as e:  # noqa
            print(tid, e, file=sys.stderr)
        made += 1
        time.sleep(1)
        if made % 100 == 0:
            json.dump(cache, open(CACHE, "w", encoding="utf-8")); print(f"  {made}", file=sys.stderr, flush=True)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    for r in d["contracts"]:
        r[F["buyerId"]] = cache.get(r[F["tenderID"]]) or r[F["buyerId"]]
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"Коди замовника: {sum(1 for r in d['contracts'] if r[F['buyerId']])} договорів", file=sys.stderr)


if __name__ == "__main__":
    main()
