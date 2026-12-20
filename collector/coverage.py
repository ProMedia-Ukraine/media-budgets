#!/usr/bin/env python3
"""
Оплата висвітлення діяльності та реклами з місцевих бюджетів (поза програмами 8410/8420).

Ради, виконкоми й управління платять медіа за «висвітлення діяльності», «розміщення інформації в ЗМІ»,
публікації рішень, ефіри тощо зі своїх адміністративних програм (0150, 0160, 0180) за КЕКВ 2240/2210.
У бюджетній звітності ці гроші злиті з іншими послугами, тому шукаємо їх у казначейських платежах Є-Data
за текстом призначення.

Етапи:
  1. Для кожного дня й коду програми завантажуємо платежі, у кеш кладемо лише ті, де в призначенні є
     хоч якісь «медійні» слова (широкий фільтр).
  2. Строгий класифікатор відбирає справжні медійні платежі й відкидає хибні (правові бази, бланки, ПЗ).

  python coverage.py --years 2025 2026 --out ../widget/data/coverage.json
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

API = "https://api.spending.gov.ua/api/v2/api/transactions/"
# Адміністративні програми рад і виконавчих органів (відомча частина + програма)
KPKS = ["0110150", "0210150", "0110160", "0210160", "0110180", "0210180",
        "0610160", "0710160", "0810160", "1010160", "1110160", "1210160", "1510160", "3710160", "3110160"]
KEEP = ["id", "trans_date", "amount", "payer_edrpou", "payer_name", "recipt_edrpou", "recipt_name",
        "payment_details", "kekv", "kpk", "budgetCode"]

BROAD = re.compile(r"(висвітл|медіа|медiа|ЗМІ|ЗМI|засоб\w* масов|газет|телеба|телекан|радіо|радiо|ефір|ефiр|публікац|публiкац|"
                   r"реклам|телеграм|telegram|інформаційн\w* послуг|iнформацiйн\w* послуг|розміщ|розмiщ|сюжет|відеорол|вiдеорол|ТРК|редакц)", re.I)
STRONG = re.compile(r"(висвітл|висвiтл|засоб\w* масов|\bЗМІ\b|\bЗМI\b|\bмедіа\b|\bмедiа\b|\bефір|\bефiр|публікац|публiкац|"
                    r"оголош\w* (в|у) газет|(в|у) газет[іiе]\b|\b(в|у)\s?газ\.|розм[іi]щ\w*\.?\s?(матер|[іi]нф)|друк\w* матер|"
                    r"сюжет|відеорол|вiдеорол|телеграм|telegram|розміщ\w* (інформац|iнформац|матеріал|матерiал|оголош|реклам|статт)|"
                    r"розмiщ\w* (iнформац|матерiал|оголош|реклам|статт)|реклам)", re.I)
MEDIA_RECIP = re.compile(r"(газет|редакц|телерад|телекан|телеба|радіо|радiо|\bТРК\b|\bТРО\b|медіа|медiа|медиа|інформаційн\w* агенц|iнформацiйн\w* агенц|видавн|вісник|вiсник|новин)", re.I)
EXCLUDE = re.compile(r"(радник\w* у сфері|радник\w* у сферi|публічн\w* закупів|публiчн\w* закупiв|сфер\w* закупів|доступ\w* до (порталу|бази|сервісу|сервiсу)|онлайн-доступ|буклет|брошур|постер|листівк|листiвк|плакат|виготовл\w* рекламн\w* продукц|рекламн\w* продукц\w* за накладн|ліга\s*закон|лiга\s*закон|ліга:закон|лiга:закон|програмн\w* (забезпеч|продукт)|бланк|ліценз|лiценз|"
                     r"інформаційно-правов|iнформацiйно-правов|правов\w* систем|M\.E\.Doc|медок|бухгалтер|1С|інтернет[- ]?послуг|"
                     r"доступ до мережі|зв.язку|телефон|охорон|сигналізац|супровід програм|оновлення програм|ЕЦП|КЕП|сертифікат|"
                     r"передплат|підписк|пiдписк|медичн|медогляд|флюор|рекламн\w* (щит|конструкц|вивіск)|банер|стенд|табличк|"
                     r"копіюв|копiюв|консультатив|навчан|\bкурс|семінар|семiнар|тренінг|тренiнг|хост[иіi]нг|hosting|веб-вузл|домен|сервер|"
                     r"обслуговуван\w* (сайт|програм|комп)|розм[іi]щ\w* [іi]нформац\w* (у|в) мереж[іi] [іi]нтернет|"
                     r"тимчас\w*\.? ?розм|прожив|гуртож|ланч|обід|кейтерин|харчуван|тех\w*\.? ?обс|ремонт|моніт|монiт|"
                     r"переплат\w* газет|дизайн|фестивал)", re.I)
GOV = re.compile(r"(рада|адміністрац|управлін|департамент|відділ|виконавч|комітет)", re.I)


def is_media_payment(t):
    d = t.get("payment_details") or ""
    r = t.get("recipt_name") or ""
    if EXCLUDE.search(d) or EXCLUDE.search(r):
        return False
    if str(t.get("kekv")) not in ("2240", "2210", "2282"):
        return False
    if GOV.search(r) and not MEDIA_RECIP.search(r):
        return False
    return bool(STRONG.search(d)) or (bool(MEDIA_RECIP.search(r)) and bool(re.search(r"(інформаційн|iнформацiйн)\w*\s+(послуг|продукц|матер)", d, re.I)))


import threading  # noqa: E402

# Спільний на всі потоки ліміт частоти запитів до державних API: не більше RATE запитів на секунду.
# 19.12.2026 Є-Data тимчасово обмежила доступ для нашої адреси після надто частих паралельних запитів —
# відтоді збирачі запитують дбайливо, а на 403/429 роблять паузу й зупиняються, якщо обмеження не знімають.
RATE = float(os.environ.get("EDATA_RATE", "6"))
_lock, _next = threading.Lock(), [0.0]


class Blocked(RuntimeError):
    pass


def _wait_turn():
    with _lock:
        now = time.monotonic()
        t = max(now, _next[0])
        _next[0] = t + 1.0 / RATE
    if t > now:
        time.sleep(t - now)


def http_json(url, tries=4, timeout=None):
    """Запит до API з повторами. Короткий тайм-аут для звичайних запитів і довший для «усіх платежів за день»."""
    import urllib.error
    last = None
    long = "kpk=" not in url and "edrpous=" not in url
    for i in range(tries):
        _wait_turn()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ProMedia-media-budgets/1.0 (+https://budgets.promedia.report/methodology/)"})
            with urllib.request.urlopen(req, timeout=timeout or (300 if long else 30)) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (403, 429):
                if i == tries - 1:
                    raise Blocked(f"Є-Data обмежила доступ (HTTP {e.code}). Збір зупинено, щоб не навантажувати портал; спробуйте пізніше.")
                time.sleep(60 * (i + 1))
                continue
            time.sleep(3 * (i + 1))
        except Exception as e:  # noqa
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def verify_collect(a, jobs):
    """Повільний перезбір: один запит за раз, кожен день-КПК двічі з проміжком, доки дві відповіді не збіжуться."""
    now = time.time()
    made, remaining, rows = 0, 0, []
    for k, day in jobs:
        f = os.path.join(a.cache_dir, f"{k}_{day}.json")
        e = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else None
        if isinstance(e, list):  # старий формат без лічильника — не довіряємо
            e = None
        e = e or {"counts": [], "at": [], "rows": []}
        if date.fromisoformat(day).weekday() < 5 and 0 in e["counts"]:  # порожні відповіді за будні з ранніх запусків не рахуємо
            e["counts"] = [c for c in e["counts"] if c]
        done = len(e["counts"]) >= 2 and e["counts"][-1] == e["counts"][-2]
        need = not done and len(e["counts"]) < 6 and (not e["at"] or now - e["at"][-1] >= a.gap_hours * 3600)
        if need and (not a.max_requests or made < a.max_requests):
            try:
                data = http_json(f"{API}?startdate={day}&enddate={day}&kpk={k}", tries=2, timeout=120)
            except Blocked:
                raise
            except Exception as ex:  # noqa — повторимо в наступному запуску
                print(f"{k} {day}: {ex}", file=sys.stderr)
                data = None
            made += 1
            # Під навантаженням Є-Data мовчки віддає порожній список замість помилки (перевірено 20.12.2026:
            # 0110150 за будній день — «[]» за 62 с). Порожня відповідь за будній день не рахується.
            if isinstance(data, list) and not data and date.fromisoformat(day).weekday() < 5:
                print(f"{k} {day}: порожня відповідь за будній день — повторимо пізніше", file=sys.stderr)
                data = None
            if isinstance(data, list):
                if data and not {"payment_details", "recipt_name", "kekv", "amount"} <= set(data[0]):
                    raise SystemExit("ЗУПИНКА: Є-Data змінила формат відповіді")
                got = [{fl: x.get(fl) for fl in KEEP} for x in data if BROAD.search((x.get("payment_details") or "") + " " + (x.get("recipt_name") or ""))]
                ids = {r["id"] for r in e["rows"]}
                e["rows"] += [r for r in got if r["id"] not in ids]
                e["counts"].append(len(data)); e["at"].append(time.time())
                json.dump(e, open(f, "w", encoding="utf-8"), ensure_ascii=False)
                done = len(e["counts"]) >= 2 and e["counts"][-1] == e["counts"][-2]
            if made % 200 == 0:
                print(f"  запитів {made}", file=sys.stderr, flush=True)
        if not done:
            remaining += 1
        rows += e["rows"]
    return rows, remaining, made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--media", default="../widget/data/media.json")
    ap.add_argument("--out", default="../widget/data/coverage.json")
    ap.add_argument("--cache-dir", default=".cache/coverage")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--no-refresh", action="store_true", help="не перезавантажувати останні тижні (лише перекласифікувати кеш)")
    # Повільний перезбір із перевіркою повноти (після 19.12.2026: Є-Data часом віддавала неповні відповіді).
    # Кожен день-КПК запитується щонайменше двічі з проміжком; повним вважається, коли дві останні відповіді
    # мають однакову кількість рядків. Рядки всіх відповідей об'єднуються за id.
    ap.add_argument("--verify", action="store_true", help="режим перезбору з подвійною перевіркою (кеш --cache-dir у новому форматі)")
    ap.add_argument("--max-requests", type=int, default=0, help="зупинитися після N запитів (0 — без обмеження)")
    ap.add_argument("--gap-hours", type=float, default=6, help="мінімальний проміжок між повторними запитами того самого дня")
    a = ap.parse_args()
    os.makedirs(a.cache_dir, exist_ok=True)
    today = date.today()
    fresh_from = "9999" if a.no_refresh else (today - timedelta(days=45)).isoformat()
    jobs = []
    for y in a.years:
        d = date(y, 1, 1)
        while d.year == y and d < today:
            for k in KPKS:
                jobs.append((k, d.isoformat()))
            d += timedelta(days=1)
    print(f"Запитів: {len(jobs)}", file=sys.stderr)

    def work(k, day):
        cache = os.path.join(a.cache_dir, f"{k}_{day}.json")
        if os.path.exists(cache) and day < fresh_from:
            return json.load(open(cache, encoding="utf-8"))
        if a.no_refresh:  # лише перекласифікація кешу: днів без кешу не запитуємо
            return []
        data = http_json(f"{API}?startdate={day}&enddate={day}&kpk={k}")
        if isinstance(data, dict):
            raise RuntimeError(f"{k} {day}: {data.get('errorMessage')}")
        if data and not {"payment_details", "recipt_name", "kekv", "amount"} <= set(data[0]):
            raise SystemExit("ЗУПИНКА: Є-Data змінила формат відповіді")
        rows = [{f: x.get(f) for f in KEEP} for x in data if BROAD.search((x.get("payment_details") or "") + " " + (x.get("recipt_name") or ""))]
        json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return rows

    if a.verify:
        rows, remaining, made = verify_collect(a, jobs)
        print(f"Запитів зроблено: {made}; неперевірених днів-КПК: {remaining} з {len(jobs)}", file=sys.stderr)
        incomplete = {"remaining": remaining, "total": len(jobs)} if remaining else None
    else:
        rows, incomplete = None, None
    errors, done = [], 0
    if rows is None:
        rows = []
        ex_jobs = jobs
    else:
        ex_jobs = []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(work, k, d) for k, d in ex_jobs]
        for f in as_completed(futs):
            done += 1
            try:
                rows.extend(f.result())
            except Exception as e:  # noqa
                if type(e).__name__ == "Blocked":  # портал обмежив доступ: зупиняємось, а не тиснемо далі
                    print(str(e), file=sys.stderr)
                    ex.shutdown(wait=False, cancel_futures=True)
                    sys.exit(3)
                errors.append(str(e))
            if done % 1000 == 0:
                print(f"  {done}/{len(jobs)}", file=sys.stderr)
    if len(errors) > 0.02 * max(len(ex_jobs), 1):
        print(f"Забагато помилок ({len(errors)}): {errors[:3]}", file=sys.stderr)
        sys.exit(1)

    seen, hits = set(), []
    for t in rows:
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        if is_media_payment(t):
            hits.append(t)

    media = json.load(open(a.media, encoding="utf-8"))
    binfo = {b["code"]: b for b in media["budgets"]}
    for c, name, region, kind in media.get("noSpend", []):
        binfo[c] = {"code": c, "name": name, "region": region, "kind": kind}

    def key(e, name):
        e = (e or "").strip()
        return e if e.strip("0").isdigit() else "name:" + re.sub(r"\s+", " ", name or "").strip()

    person = re.compile(r"^[А-ЯІЇЄҐ][а-яіїєґ'’`-]+\s+[А-ЯІЇЄҐ][а-яіїєґ'’`-]+\s+[А-ЯІЇЄҐ][а-яіїєґ'’`-]+$|^[А-ЯІЇЄҐ'’`-]{2,}\s+[А-ЯІЇЄҐ'’`-]{2,}\s+[А-ЯІЇЄҐ'’`-]{2,}$")
    orgm = re.compile(r"(\b(ТОВ|ПП|ПАТ|ПРАТ|АТ|КП|ДП|ТзОВ|ФОП|ФО-П)\b|[Рр]едакц|\")")
    recips, payers = {}, {}
    for t in hits:
        y, m, amt = t["trans_date"][:4], int(t["trans_date"][5:7]) - 1, float(t["amount"] or 0)
        bc = t.get("budgetCode") or ""
        b = binfo.get(bc, {})
        rk = key(t["recipt_edrpou"], t["recipt_name"])
        r = recips.setdefault(rk, {"key": rk, "name": re.sub(r"\s+", " ", t["recipt_name"] or "").strip(), "masked": rk.startswith("name:"),
                                   "years": defaultdict(lambda: {"total": 0.0, "n": 0}), "payers": defaultdict(lambda: {"name": "", "budget": "", "amount": 0.0, "n": 0}),
                                   "regions": defaultdict(float), "budgets": defaultdict(float), "examples": []})
        r["years"][y]["total"] += amt; r["years"][y]["n"] += 1
        pk = key(t["payer_edrpou"], t["payer_name"])
        pp = r["payers"][pk]; pp["name"] = t["payer_name"]; pp["budget"] = bc; pp["amount"] += amt; pp["n"] += 1
        r["regions"][b.get("region") or ""] += amt
        r["budgets"][bc] += amt
        if len(r["examples"]) < 3 and amt >= 1000:
            r["examples"].append({"date": t["trans_date"][:10], "payer": t["payer_name"], "amount": amt, "id": t.get("id"), "payerCode": t.get("payer_edrpou"),
                                  "details": re.sub(r"^[0-9/;,\s]*\d{4};?\s*", "", (t["payment_details"] or ""))[:220]})
        p = payers.setdefault(pk, {"key": pk, "name": t["payer_name"], "budget": bc, "budgetName": b.get("name"), "region": b.get("region"),
                                   "years": defaultdict(lambda: {"total": 0.0, "n": 0})})
        p["years"][y]["total"] += amt; p["years"][y]["n"] += 1

    def fin_r(r):
        reg = max(r["regions"].items(), key=lambda kv: kv[1])[0] if r["regions"] else ""
        return {"key": r["key"], "name": r["name"], "masked": r["masked"], "region": reg,
                "budgets": [b for b, _ in sorted(r["budgets"].items(), key=lambda kv: -kv[1])][:30],
                "years": {y: {"total": round(v["total"], 2), "n": v["n"]} for y, v in r["years"].items()},
                "payers": sorted([{"name": v["name"], "budget": v["budget"], "amount": round(v["amount"], 2), "n": v["n"]} for v in r["payers"].values()], key=lambda x: -x["amount"])[:15],
                "examples": r["examples"]}

    out = {
        "source": "Є-Data (api.spending.gov.ua): платежі адміністративних програм місцевих бюджетів (0150, 0160, 0180), відібрані за текстом призначення",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "years": [str(y) for y in a.years],
        "kpks": KPKS,
        "scanned": len(seen),
        "incomplete": incomplete,
        "hitIds": sorted(int(t["id"]) for t in hits if str(t.get("id") or "").isdigit()),
        "recipients": sorted((fin_r(r) for r in recips.values()), key=lambda r: -sum(v["total"] for v in r["years"].values())),
        "payers": sorted(({**{k: v for k, v in p.items() if k != "years"}, "years": {y: {"total": round(v["total"], 2), "n": v["n"]} for y, v in p["years"].items()}} for p in payers.values()),
                         key=lambda p: -sum(v["total"] for v in p["years"].values())),
    }
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Медійних платежів: {len(hits)} з {len(seen)} кандидатів; отримувачів {len(out['recipients'])}, платників {len(out['payers'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
