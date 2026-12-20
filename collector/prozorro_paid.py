"""Фактично сплачені суми за договорами Prozorro (рішення Андрія Яніцького, 20.12.2026: рахувати лише виконані
договори й суми, що за ними пройшли).

Для кожного медійного договору: картка закупівлі (summary → внутрішній id) → закупівля (id договору, код ЄДРПОУ
замовника) → договір (статус, поточна вартість зі змінами, amountPaid — «сума оплати за договором» зі звіту про
виконання, який замовник вносить при закритті договору). Додає поля paid, status (актуальний) і buyerId.

Не швидше 2 запитів/с; кеш .cache/prozorro/paid.json (договір, закритий як виконаний, більше не перезапитується;
діючі перезапитуються не частіше ніж раз на --recheck-days днів).
Запуск: python prozorro_paid.py --data ../widget/data [--max 20000]"""
import argparse, json, os, sys, time, urllib.request
from datetime import datetime, timezone

CACHE = ".cache/prozorro/paid.json"
_last = [0.0]


def get(url):
    wait = 0.5 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for i in range(4):
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ProMedia media-budgets)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After") or 30)); continue
            if e.code == 404:
                return None
            if i == 3: raise
            time.sleep(5 * (i + 1))
        except Exception:
            if i == 3: raise
            time.sleep(5 * (i + 1))


def fetch(tender_id, contract_id):
    s = get(f"https://prozorro.gov.ua/api/tenders/{tender_id}/summary")
    if not s or not s.get("id"):
        return None
    t = (get(f"https://public-api.prozorro.gov.ua/api/2.5/tenders/{s['id']}") or {}).get("data") or {}
    buyer = ((t.get("procuringEntity") or {}).get("identifier") or {}).get("id")
    out = {}
    for c in t.get("contracts") or []:
        if contract_id and c.get("contractID") != contract_id:
            continue
        d = (get(f"https://public-api.prozorro.gov.ua/api/2.5/contracts/{c['id']}") or {}).get("data") or c
        ap = d.get("amountPaid") or {}
        out = {"status": d.get("status"), "value": (d.get("value") or {}).get("amount"), "paid": ap.get("amount"),
               "buyerId": str(buyer) if buyer else None, "at": datetime.now(timezone.utc).strftime("%Y-%m-%d")}
        break
    return out or {"status": None, "buyerId": str(buyer) if buyer else None, "at": datetime.now(timezone.utc).strftime("%Y-%m-%d")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    ap.add_argument("--max", type=int, default=20000)
    ap.add_argument("--recheck-days", type=int, default=25)
    ap.add_argument("--apply-only", action="store_true", help="лише перенести кеш у prozorro.json, без запитів")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    p = os.path.join(a.data, "prozorro.json")
    d = json.load(open(p, encoding="utf-8"))
    for f in ("buyerId", "paid"):
        if f not in d["fields"]:
            d["fields"].append(f); d["contracts"] = [r + [None] for r in d["contracts"]]
    F = {k: i for i, k in enumerate(d["fields"])}
    today = datetime.now(timezone.utc)

    def stale(k):
        c = cache.get(k)
        if not c:
            return True
        if c.get("status") in ("terminated", "cancelled"):
            return False
        return (today - datetime.fromisoformat(c["at"]).replace(tzinfo=timezone.utc)).days >= a.recheck_days

    todo = [] if a.apply_only else [r for r in d["contracts"] if r[F["media"]] and stale(r[F["contractID"]])]
    print(f"Договорів до перевірки: {len(todo)}", file=sys.stderr, flush=True)
    for n, r in enumerate(todo[: a.max], 1):
        try:
            res = fetch(r[F["tenderID"]], r[F["contractID"]])
            if res:
                cache[r[F["contractID"]]] = res
        except Exception as e:  # noqa
            print(r[F["contractID"]], e, file=sys.stderr)
        if n % 100 == 0:
            json.dump(cache, open(CACHE, "w", encoding="utf-8")); print(f"  {n}", file=sys.stderr, flush=True)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    done = 0
    for r in d["contracts"]:
        c = cache.get(r[F["contractID"]])
        if not c:
            continue
        done += 1
        if c.get("status"):
            r[F["status"]] = c["status"]
        if c.get("buyerId"):
            r[F["buyerId"]] = c["buyerId"]
        r[F["paid"]] = c.get("paid") if c.get("status") == "terminated" else None
    d["paidChecked"] = today.strftime("%Y-%m-%d")
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    med = [r for r in d["contracts"] if r[F["media"]]]
    term = [r for r in med if r[F["status"]] == "terminated"]
    print(f"Перевірено: {done}; медійних {len(med)}, виконаних {len(term)}, зі сумою оплати {sum(1 for r in term if r[F['paid']] is not None)}", file=sys.stderr)


if __name__ == "__main__":
    main()
