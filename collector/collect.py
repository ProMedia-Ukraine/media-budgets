#!/usr/bin/env python3
"""
Збирач даних про видатки місцевих бюджетів на медіа (ФКВ 0830)
з офіційного публічного API порталу «Відкритий бюджет» (api.openbudget.gov.ua).

Що робить:
  1. Завантажує довідник місцевих бюджетів (BUDG) і бере чинні бюджети
     (обласні, районні, бюджети громад, бюджет міста Києва).
  2. Для кожного бюджету й року завантажує видатки за програмною класифікацією
     (щомісячні, накопичувальні) і залишає тільки рядки з ФКВ 0830.
  3. Перераховує накопичувальні суми в помісячні та зберігає компактний
     data/media.json для віджета.

Запуск:
  python collect.py --years 2024 2025 2026 --out ../widget/data/media.json

Потрібен лише Python 3.9+ (без сторонніх бібліотек).
"""
import argparse
import csv
import io
import json
import os
import sys
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

API = "https://api.openbudget.gov.ua"
FK_MEDIA = "0830"
# Колонки, без яких дані не можна правильно прочитати. Якщо портал змінить формат відповіді,
# збір зупиниться з помилкою, а не мовчки запише нулі.
REQUIRED_DATA_COLS = {"REP_PERIOD", "FUND_TYP", "COD_BUDGET", "COD_CONS_MB_PK", "COD_CONS_MB_FK",
                      "COD_CONS_EK", "ZAT_AMT", "FAKT_AMT"}
REQUIRED_BUDG_FIELDS = {"codebudg", "namebudg", "codeRegion", "signBudg", "details", "beginDate", "endDate"}


class SchemaError(RuntimeError):
    """Портал змінив структуру даних."""
# Коди регіонів у кодах бюджетів (перші дві цифри)
REGIONS = {
    "02": "Вінницька", "03": "Волинська", "04": "Дніпропетровська", "05": "Донецька",
    "06": "Житомирська", "07": "Закарпатська", "08": "Запорізька", "09": "Івано-Франківська",
    "10": "Київська", "11": "Кіровоградська", "12": "Луганська", "13": "Львівська",
    "14": "Миколаївська", "15": "Одеська", "16": "Полтавська", "17": "Рівненська",
    "18": "Сумська", "19": "Тернопільська", "20": "Харківська", "21": "Херсонська",
    "22": "Хмельницька", "23": "Черкаська", "24": "Чернівецька", "25": "Чернігівська",
    "26": "м. Київ",
}
# Тип бюджету за ознакою signBudg
def budget_kind(sign: str) -> str:
    if sign == "o":
        return "обласний"
    if sign.startswith("r") or sign.startswith("vr"):
        return "районний"
    if sign == "v":  # бюджет міста Києва
        return "міський (Київ)"
    return "громада"


def http_get(url: str, timeout: int = 120, tries: int = 4) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Не вдалося завантажити {url}: {last}")


def load_budgets(cache_path: str | None = None) -> list[dict]:
    """Чинні місцеві бюджети (details=1, не припинені до 2024 р.), без тимчасово окупованих АРК і Севастополя."""
    if cache_path and os.path.exists(cache_path):
        raw = json.load(open(cache_path, encoding="utf-8"))
    else:
        raw = json.loads(http_get(f"{API}/items/BUDG", timeout=600).decode("utf-8"))
        if cache_path:
            json.dump(raw, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)
    if not isinstance(raw, list) or not raw:
        raise SchemaError("Довідник BUDG порожній або не є списком")
    missing = REQUIRED_BUDG_FIELDS - set(raw[0].keys())
    if missing:
        raise SchemaError(f"У довіднику BUDG немає полів {sorted(missing)}: формат API змінився")
    latest = {}
    for x in sorted(raw, key=lambda x: x.get("beginDate") or ""):
        if x.get("details") != 1:
            continue
        if x.get("endDate") and x["endDate"] < "2024-01-01":
            continue
        latest[x["codebudg"]] = x
    out = []
    for code, x in latest.items():
        reg = x.get("codeRegion")
        if reg not in REGIONS:  # 01 АРК, 27 Севастополь, 99 держбюджет
            continue
        out.append({
            "code": code,
            "name": x.get("namebudg"),
            "region": REGIONS[reg],
            "kind": budget_kind(x.get("signBudg") or ""),
        })
    return sorted(out, key=lambda b: b["code"])


def fetch_media_rows(code: str, year: int) -> list[dict]:
    url = (f"{API}/api/public/localBudgetData?budgetCode={code}&budgetItem=EXPENSES"
           f"&classificationType=PROGRAM&period=MONTH&year={year}")
    text = http_get(url).decode("utf-8", errors="replace")
    rows = []
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    header = set(reader.fieldnames or [])
    if text.strip() and not (REQUIRED_DATA_COLS <= header):
        raise SchemaError(f"Бюджет {code}, {year}: у відповіді немає колонок {sorted(REQUIRED_DATA_COLS - header)} — формат API змінився")
    for r in reader:
        if not r.get("REP_PERIOD") or not r["REP_PERIOD"][:2].isdigit():
            raise SchemaError(f"Бюджет {code}, {year}: незрозумілий період {r.get('REP_PERIOD')!r}")
        if r.get("COD_CONS_MB_FK") != FK_MEDIA or r.get("FUND_TYP") != "T":
            continue
        rows.append(r)
    return rows


def num(v) -> float:
    try:
        return float(str(v).replace(",", ".")) if v not in (None, "") else 0.0
    except ValueError:
        return 0.0


def summarize(rows: list[dict]) -> dict | None:
    """Накопичувальні рядки -> помісячні суми за програмами (8410/8420/інші) та КЕКВ."""
    if not rows:
        return None
    cum = {}       # (month) -> fact total (EK 0000)
    cum_prog = {}  # (prog4, month) -> fact
    cum_ek = {}    # (ek, month) -> fact
    plan = {}      # month -> річний розпис з урахуванням змін (EK 0000)
    for r in rows:
        m = int(r["REP_PERIOD"].split(".")[0])
        prog = (r.get("COD_CONS_MB_PK") or "")[-4:]
        ek = r.get("COD_CONS_EK") or ""
        fact = num(r.get("FAKT_AMT"))
        if ek == "0000":
            cum[m] = cum.get(m, 0) + fact
            plan[m] = plan.get(m, 0) + num(r.get("ZAT_AMT"))
            cum_prog[(prog, m)] = cum_prog.get((prog, m), 0) + fact
        else:
            cum_ek[(ek, m)] = cum_ek.get((ek, m), 0) + fact
    months = sorted(cum)
    last = months[-1]
    monthly = []
    prev = 0.0
    for m in range(1, last + 1):
        c = cum.get(m, prev)
        monthly.append(round(c - prev, 2))
        prev = c
    progs = {}
    for (p, m), v in cum_prog.items():
        if m == last:
            key = p if p in ("8410", "8420") else "other"
            progs[key] = round(progs.get(key, 0) + v, 2)
    eks = {}
    for (e, m), v in cum_ek.items():
        if m == last and v:
            eks[e] = round(eks.get(e, 0) + v, 2)
    return {
        "lastMonth": last,
        "fact": round(cum[last], 2),
        "plan": round(plan.get(last, 0), 2),
        "monthly": monthly,
        "programs": progs,
        "econ": eks,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--out", default="../widget/data/media.json")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--cache-dir", default=".cache")
    ap.add_argument("--limit", type=int, default=0, help="для тесту: лише перші N бюджетів")
    args = ap.parse_args()

    os.makedirs(args.cache_dir, exist_ok=True)
    budgets = load_budgets(os.path.join(args.cache_dir, "budg.json"))
    if args.limit:
        budgets = budgets[: args.limit]
    print(f"Бюджетів: {len(budgets)}; роки: {args.years}", file=sys.stderr)

    results: dict[str, dict] = {b["code"]: {} for b in budgets}
    errors = []
    jobs = [(b["code"], y) for b in budgets for y in args.years]

    def work(code, year):
        cache = os.path.join(args.cache_dir, f"{code}_{year}.json")
        # роки, старші за попередній, беремо з кешу; поточний і попередній завжди оновлюємо
        # (у січні–лютому ще доходять уточнені дані за грудень попереднього року)
        if os.path.exists(cache) and year < datetime.now().year - 1:
            return code, year, json.load(open(cache, encoding="utf-8"))
        rows = fetch_media_rows(code, year)
        json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return code, year, rows

    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(work, c, y) for c, y in jobs]
        for f in as_completed(futs):
            done += 1
            try:
                code, year, rows = f.result()
                s = summarize(rows)
                if s:
                    results[code][str(year)] = s
            except SchemaError as e:
                print(f"ЗУПИНКА: {e}", file=sys.stderr)
                ex.shutdown(cancel_futures=True)
                sys.exit(2)
            except Exception as e:  # noqa
                errors.append(str(e))
            if done % 200 == 0:
                print(f"  {done}/{len(jobs)}", file=sys.stderr)

    out_budgets = []
    no_spend = []  # бюджети без видатків на медіа — щоб пошук у віджеті міг це показати
    for b in budgets:
        if results[b["code"]]:
            out_budgets.append({**b, "years": results[b["code"]]})
        else:
            no_spend.append([b["code"], b["name"], b["region"], b["kind"]])

    # останній доступний місяць кожного року (за максимумом серед бюджетів)
    last_month = {}
    for b in out_budgets:
        for y, s in b["years"].items():
            last_month[y] = max(last_month.get(y, 0), s["lastMonth"])

    payload = {
        "source": "api.openbudget.gov.ua — localBudgetData (EXPENSES, PROGRAM, MONTH), ФКВ 0830",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "years": [str(y) for y in args.years],
        "lastMonth": last_month,
        "budgetsChecked": len(budgets),
        "errors": len(errors),
        "budgets": out_budgets,
        "noSpend": no_spend,
    }
    if errors:
        print("Перші помилки:", *errors[:5], sep="\n  ", file=sys.stderr)
        # якщо помилок забагато — не перезаписуємо добрі дані поганими
        if len(errors) > 0.05 * len(jobs):
            print(f"Забагато помилок ({len(errors)} з {len(jobs)}), файл не оновлено.", file=sys.stderr)
            sys.exit(1)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Готово: {len(out_budgets)} бюджетів з видатками на медіа, помилок: {len(errors)} -> {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
