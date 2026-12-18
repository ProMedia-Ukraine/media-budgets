#!/usr/bin/env python3
"""
Збирач казначейських платежів за програмами 8410 «Фінансова підтримка медіа» та 8420 «Інші заходи
у сфері медіа» з порталу Є-Data (api.spending.gov.ua).

API віддає платежі без ЄДРПОУ платника лише за один день, тому запитуємо кожен день окремо для кожного
повного коду програмної класифікації (КПКВКМБ, 7 цифр: відомча частина + 8410/8420).

Запуск:
  python edata.py --years 2024 2025 2026 --out ../widget/data/recipients.json
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

API = "https://api.spending.gov.ua/api/v2/api/transactions/"
# Повні коди КПКВКМБ, під якими місцеві бюджети проводять видатки на медіа (виявлено вибіркою днів).
# Відомча частина: 01 — рада, 02 — виконавчий орган, 10 — культура, 23 — ОВА/РДА, 31/32 — інші, 50 — ...
DEPTS = ["011", "021", "101", "231", "311", "321", "501", "061", "371", "241", "251"]
PROGRAMS = ["8410", "8420"]
KEEP = ["id", "trans_date", "amount", "payer_edrpou", "payer_name", "recipt_edrpou", "recipt_name",
        "payment_details", "kekv", "kpk", "budgetCode", "region_id"]
REQUIRED = {"trans_date", "amount", "payer_edrpou", "recipt_edrpou", "kpk", "kekv", "budgetCode"}


class SchemaError(RuntimeError):
    pass


def http_json(url, tries=5):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def fetch_day(kpk, day):
    data = http_json(f"{API}?startdate={day}&enddate={day}&kpk={kpk}")
    if isinstance(data, dict):
        raise RuntimeError(f"{kpk} {day}: {data.get('errorMessage')}")
    if data and not REQUIRED <= set(data[0].keys()):
        raise SchemaError(f"Є-Data змінила формат: немає полів {sorted(REQUIRED - set(data[0].keys()))}")
    return [{k: x.get(k) for k in KEEP} for x in data]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--out", default="../widget/data/edata-raw.json")
    ap.add_argument("--cache-dir", default=".cache/edata")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--kpk", nargs="*", help="повні коди КПКВК замість місцевих 8410/8420 (для держбюджету)")
    ap.add_argument("--kpk-from-state", help="взяти коди програм із state.json")
    args = ap.parse_args()
    os.makedirs(args.cache_dir, exist_ok=True)

    today = date.today()
    kpks = [d + p for d in DEPTS for p in PROGRAMS]
    per_year = None
    if args.kpk_from_state:
        progs = json.load(open(args.kpk_from_state, encoding="utf-8"))["programs"]
        kpks = [p["code"] for p in progs]
        # лише програми, що мали видатки в цьому році (коди держпрограм змінюються між роками)
        per_year = {y: [p["code"] for p in progs if str(y) in p["years"] and p["years"][str(y)]["fact"]] for y in args.years}
        cur = max(args.years)
        if str(cur - 1) in {k for p in progs for k in p["years"]}:
            per_year[cur] = sorted(set(per_year.get(cur, [])) | set(per_year.get(cur - 1, [])) if not per_year.get(cur) else per_year[cur])
    elif args.kpk:
        kpks = args.kpk
    jobs = []
    for y in args.years:
        d = date(y, 1, 1)
        while d.year == y and d < today:
            for k in (per_year.get(y, kpks) if per_year else kpks):
                jobs.append((k, d.isoformat()))
            d += timedelta(days=1)
    print(f"Запитів: {len(jobs)} (кодів програм {len(kpks)})", file=sys.stderr)

    fresh_from = (today - timedelta(days=45)).isoformat()  # останні тижні перевантажуємо: платежі довантажуються

    def work(kpk, day):
        cache = os.path.join(args.cache_dir, f"{kpk}_{day}.json")
        if os.path.exists(cache) and day < fresh_from:
            return json.load(open(cache, encoding="utf-8"))
        rows = fetch_day(kpk, day)
        json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return rows

    rows, errors, done = [], [], 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, k, d): (k, d) for k, d in jobs}
        for f in as_completed(futs):
            done += 1
            try:
                rows.extend(f.result())
            except SchemaError as e:
                print(f"ЗУПИНКА: {e}", file=sys.stderr)
                ex.shutdown(cancel_futures=True)
                sys.exit(2)
            except Exception as e:  # noqa
                errors.append(str(e))
            if done % 1000 == 0:
                print(f"  {done}/{len(jobs)}", file=sys.stderr)

    seen, uniq = set(), []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        uniq.append(r)
    out = {
        "source": "api.spending.gov.ua — transactions",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "years": [str(y) for y in args.years],
        "kpks": kpks,
        "requests": len(jobs),
        "errors": len(errors),
        "transactions": uniq,
    }
    if errors and len(errors) > 0.02 * len(jobs):
        print(f"Забагато помилок ({len(errors)}), файл не оновлено. Перші: {errors[:3]}", file=sys.stderr)
        sys.exit(1)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Готово: {len(uniq)} платежів, помилок {len(errors)} -> {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
