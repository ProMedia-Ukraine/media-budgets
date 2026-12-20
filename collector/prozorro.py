#!/usr/bin/env python3
"""
Договори на медійні послуги в Prozorro: реклама, зв'язки з громадськістю, виробництво відео,
теле- й радіопослуги, інформаційні агентства. Головне призначення — побачити замовників, яких немає
в казначейських даних: комунальні й державні підприємства (КП, КНП, ДП, АТ), а також університети,
школи, лікарні й органи влади, які купують ці послуги через закупівлі.

Джерело: пошук договорів prozorro.gov.ua/api/search/contracts (фільтр за точним кодом ДК 021 і датою
підписання), назва предмета — пошук закупівлі за її номером. Сума — вартість договору, а не фактична оплата.

  python prozorro.py --since 2025-01-01 --out ../widget/data/prozorro.json
"""
import argparse
import threading
import urllib.error
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

SEARCH = "https://prozorro.gov.ua/api/search/{kind}?{q}"
# Точні коди ДК 021:2015 (пошук Prozorro не включає підкоди автоматично)
CPV = {
    "ads": ["79340000-9", "79341000-6", "79341100-7", "79341200-8", "79341400-0", "79342000-3", "79342200-5"],
    "pr": ["79416000-3", "79416100-4", "79416200-5"],
    "video": ["92100000-2", "92110000-5", "92111000-2", "92111100-3", "92111200-4", "92111210-7", "92111220-0", "92111230-3",
              "92111240-6", "92111250-9", "92111260-2", "92111300-5", "92111310-8", "92111320-1", "92112000-9"],
    "broadcast": ["92200000-3", "92210000-6", "92211000-3", "92220000-9", "92221000-6", "92226000-1"],
    "agency": ["92400000-5"],
}
GROUP_NAMES = {"ads": "Реклама й маркетинг", "pr": "Зв'язки з громадськістю", "video": "Виробництво відео й фільмів",
               "broadcast": "Теле- й радіопослуги", "agency": "Інформаційні агентства"}
# Предмети, які не є оплатою медіа: зовнішня реклама, поліграфія, сувеніри, заходи, опитування тощо
EXCLUDE = re.compile(r"(банер|бaнер|білборд|бiлборд|бігборд|сіт[іи]лайт|ситилайт|стенд|вивіск|вивiск|табличк|сувенір|сувенiр|"
                     r"поліграф|полiграф|календар|прапор|брошур|буклет|листівк|листiвк|плакат|флаєр|візитк|друк|наклейк|"
                     r"аукціон|аукцiон|опитув|навчан|тренінг|семінар|конференц|виставк|фестивал|форум|концерт|свят|"
                     r"оренд|монтаж\w* та демонтаж|конструкц|лайтбокс|світлов|вітрин|оформлен\w* (фасад|примiщ|приміщ)|"
                     r"брендуван|консультац\w* послуг\w* (у|в) сфер\w* управл|зовнішн\w* реклам|зовнiшн\w* реклам|відеоспостереж|вiдеоспостереж|домофон|кабельн\w* телебач|телебачення для|IPTV|антен|обладнан)", re.I)
# Розподіл за предметом закупівлі (рішення Андрія Яніцького 19.12.2026 після фактчеку):
# коди реклами й PR охоплюють багато немедійного (вакансії на job-сайтах, наліпки, SEO, помилкові коди),
# тому договори з цих груп вважаємо медійними лише тоді, коли предмет прямо вказує на медіа.
# Ведення власних сторінок у соцмережах (SMM), таргетинг і «діджитал» без згадки медіа — не оплата медіа: інша реклама.
MEDIA_TITLE = re.compile(r"(ефір|ефiр|телеба|телебе|телеві|телевi|радіо|радiо|газет|журнал|друкован\w* видан|засоб\w* масов|\bмедіа|\bмедiа|"
                         r"висвітл|висвiтл|публікац|публiкац|відео|вiдео|ролик|фільм|фiльм|серіал|серiал|сюжет|інформаційн\w* агентств|"
                         r"новин|онлайн[- ]видан|інтернет[- ]видан|подкаст|трансляц|мовлен|"
                         r"реклам\w* (в|у) (мереж\w* )?інтернет|розміщ\w* (інформац|матеріал|реклам|статт|оголошен\w* (в|у) (газет|ЗМІ|медіа))|"
                         r"розмiщ\w* (iнформац|матерiал|реклам)|інформаційн\w* продукц)", re.I)
MEDIA_ABBR = re.compile(r"\bЗМІ\b|\bЗМI\b|\bТБ\b")
NONMEDIA_TITLE = re.compile(r"(вакансі|вакансi|резюме|наліпк|налiпк|наклейк|\bSEO\b|пошуков\w* оптиміз|водопостач|водовідвед|водовiдвед|абонентськ\w* обслуг|"
                            r"тендер|закупівел|закупiвел|маркетплейс|сіт[іи]-?лайт|постер|макет|магніт|магнiт|пакет|упаков|футболк|ручк|"
                            r"дослідж\w* ринку|маркетингов\w* дослідж|опитуван|біл-?борд|бiл-?борд|білборд|зовнішн\w* носі|зовнiшн\w* носi|промотур)", re.I)
OWN_CPV_GROUPS = ("video", "broadcast", "agency")  # коди самі описують медійну послугу
# ...але не тоді, коли це технічні послуги на заходах чи зйомка власних вистав і концертів закладів культури
# (фактчек 19.12.2026: «послуги відеоінженера за пультом», «зйомка та монтаж вистави»)
TECH_TITLE = re.compile(r"(вистав|концерт|фестивал|пульт|звукопідсил|звукорежис|світлов|сценічн|технічн\w* (супровід|забезпеч|обслуг)|"
                        r"оренд\w*|обладнан|прокат|\bLED\b|лед-екран|екран\w* під час|трансляці\w* (засідань|сесі)|онлайн[- ]трансляці\w* засідан)", re.I)


def is_media(group, title):
    t = title or ""
    if NONMEDIA_TITLE.search(t):
        return False
    if group in OWN_CPV_GROUPS:
        return not TECH_TITLE.search(t)
    return bool(MEDIA_TITLE.search(t) or MEDIA_ABBR.search(t))


BUYER_TYPES = [
    ("Комунальні підприємства", re.compile(r"(КОМУНАЛЬН\w* (НЕКОМЕРЦ\w* )?ПІДПРИЄМ|\bКП\b|\bКНП\b|КОМУНАЛЬНЕ ПІДПРИЄМСТВО)", re.I)),
    ("Державні підприємства й компанії", re.compile(r"(ДЕРЖАВН\w* ПІДПРИЄМ|ДЕРЖАВН\w* НЕКОМЕРЦ\w* ТОВАРИСТВ|\bДНТ\b|\bДП\b|АКЦІОНЕРН\w* ТОВАРИСТВ|\bАТ\b|\bПАТ\b|\bПРАТ\b|ДОЧІРН)", re.I)),
    ("Заклади освіти й науки", re.compile(r"(УНІВЕРСИТЕТ|УНIВЕРСИТЕТ|ІНСТИТУТ|ІНСТИТУТ|АКАДЕМ|КОЛЕДЖ|ЛІЦЕЙ|ЛIЦЕЙ|ГІМНАЗ|ШКОЛ|ЗАКЛАД\w* (ВИЩОЇ|ЗАГАЛЬНОЇ|ДОШКІЛ|ОСВІТ)|ДИТЯЧ\w* САДОК)", re.I)),
    ("Заклади охорони здоров'я", re.compile(r"(ЛІКАРН|ЛIКАРН|МЕДИЧН|ПОЛІКЛІН|ДІАГНОСТИЧ|ЛІКУВАЛЬН|ОНКОЛОГ|ЦЕНТР ПЕРВИННОЇ|ПОЛОГОВ|САНАТОР)", re.I)),
    ("Органи влади й місцевого самоврядування", re.compile(r"(РАДА|РАДИ|АДМІНІСТРАЦ|УПРАВЛІНН|ДЕПАРТАМЕНТ|ВІДДІЛ|МІНІСТЕРСТВ|СЛУЖБ|АГЕНТСТВ|КОМІСІ|ІНСПЕКЦ|ФОНД)", re.I)),
    ("Заклади культури", re.compile(r"(ТЕАТР|МУЗЕ|БІБЛІОТЕК|ПАЛАЦ КУЛЬТУР|БУДИНОК КУЛЬТУР|ФІЛАРМОН|КУЛЬТУРН)", re.I)),
]


def buyer_type(name):
    for t, rx in BUYER_TYPES:
        if rx.search(name or ""):
            return t
    return "Інші"


_lock = threading.Lock()
_next = [0.0]
RATE = float(os.environ.get("PROZORRO_RATE", "2"))  # запитів на секунду на весь процес


def _throttle():
    with _lock:
        now = time.monotonic()
        t = max(now, _next[0])
        _next[0] = t + 1.0 / RATE
    time.sleep(max(0.0, t - time.monotonic()))


def call(kind, q, tries=6):
    url = SEARCH.format(kind=kind, q=urllib.parse.urlencode(q))
    last = None
    for i in range(tries):
        _throttle()
        try:
            req = urllib.request.Request(url, data=b"{}", headers={"User-Agent": "Mozilla/5.0 (ProMedia media-budgets)", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = e
            # 429: портал просить сповільнитися — чекаємо довше й притримуємо всі потоки
            wait = int(e.headers.get("Retry-After") or 0) or (30 * (i + 1) if e.code == 429 else 3 * (i + 1))
            if e.code == 429:
                with _lock:
                    _next[0] = max(_next[0], time.monotonic() + wait)
            time.sleep(wait)
        except Exception as e:  # noqa
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def contracts_window(cpv, d1, d2):
    q = {"cpv[0]": cpv, "date[dateSigned][start]": d1, "date[dateSigned][end]": d2}
    first = call("contracts", {**q, "page": 1})
    total = first.get("total", 0)
    if total >= 1000 and d1 != d2:  # пошук не віддає понад 1000: ділимо вікно
        mid = (date.fromisoformat(d1) + (date.fromisoformat(d2) - date.fromisoformat(d1)) / 2).isoformat()
        nxt = (date.fromisoformat(mid) + timedelta(days=1)).isoformat()
        return contracts_window(cpv, d1, mid) + contracts_window(cpv, nxt, d2)
    rows = list(first.get("data", []))
    per = first.get("per_page", 20) or 20
    for p in range(2, (total + per - 1) // per + 1):
        rows += call("contracts", {**q, "page": p}).get("data", [])
    for r in rows:
        r["_cpv"], r["_week"] = cpv, d1
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01")
    ap.add_argument("--out", default="../widget/data/prozorro.json")
    ap.add_argument("--cache-dir", default=".cache/prozorro")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    os.makedirs(a.cache_dir, exist_ok=True)
    today = date.today()
    fresh_from = (today - timedelta(days=60)).isoformat()
    weeks = []
    d = date.fromisoformat(a.since)
    while d <= today:
        weeks.append((d.isoformat(), min(d + timedelta(days=6), today).isoformat()))
        d += timedelta(days=7)
    cpvs = [c for g in CPV.values() for c in g]
    jobs = [(c, w1, w2) for c in cpvs for (w1, w2) in weeks]
    print(f"Запитів (код × тиждень): {len(jobs)}", file=sys.stderr, flush=True)

    def work(c, w1, w2):
        cache = os.path.join(a.cache_dir, f"c_{c}_{w1}.json")
        if os.path.exists(cache) and w2 < fresh_from:
            return json.load(open(cache, encoding="utf-8"))
        rows = contracts_window(c, w1, w2)
        json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return rows

    rows, errors = [], []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(work, *j) for j in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            try:
                rows += f.result()
            except Exception as e:  # noqa
                errors.append(str(e))
            if i % 500 == 0:
                print(f"  {i}/{len(jobs)}", file=sys.stderr, flush=True)
    if len(errors) > 0.02 * len(jobs):
        print(f"Забагато помилок ({len(errors)}): {errors[:3]}", file=sys.stderr)
        sys.exit(1)
    if rows and not {"contractID", "value", "buyer", "suppliers"} <= set(rows[0]):
        raise SystemExit("ЗУПИНКА: пошук Prozorro змінив формат відповіді")
    seen, contracts = set(), []
    for r in rows:
        if r["contractID"] in seen:
            continue
        seen.add(r["contractID"])
        contracts.append(r)

    # назви предметів закупівель (за номером закупівлі)
    titles_path = os.path.join(a.cache_dir, "titles.json")
    titles = json.load(open(titles_path, encoding="utf-8")) if os.path.exists(titles_path) else {}
    tids = sorted({re.sub(r"-[a-z]\d+$", "", c["contractID"]) for c in contracts} - set(titles))
    print(f"Договорів: {len(contracts)}; назв закупівель дозавантажити: {len(tids)}", file=sys.stderr, flush=True)

    def title(tid):
        d = call("tenders", {"text": tid, "page": 1})
        hit = next((x for x in d.get("data", []) if x.get("tenderID") == tid), None)
        return tid, (hit or {}).get("title", "")

    with ThreadPoolExecutor(a.workers) as ex:
        for i, f in enumerate(as_completed([ex.submit(title, t) for t in tids]), 1):
            try:
                t, ttl = f.result()
                titles[t] = ttl
            except Exception as e:  # noqa
                errors.append(str(e))
            if i % 500 == 0:
                json.dump(titles, open(titles_path, "w", encoding="utf-8"), ensure_ascii=False)
                print(f"  назви {i}/{len(tids)}", file=sys.stderr, flush=True)
    json.dump(titles, open(titles_path, "w", encoding="utf-8"), ensure_ascii=False)

    group_of = {c: g for g, cs in CPV.items() for c in cs}
    out_rows, excluded = [], 0
    for c in contracts:
        tid = re.sub(r"-[a-z]\d+$", "", c["contractID"])
        ttl = titles.get(tid, "")
        if EXCLUDE.search(ttl):
            excluded += 1
            continue
        if c.get("status") in ("cancelled",):
            continue
        buyer = (c.get("buyer") or {}).get("name") or ((c.get("buyer") or {}).get("identifier") or {}).get("legalName") or ""
        sup = "; ".join(s.get("name") or (s.get("identifier") or {}).get("legalName") or "" for s in c.get("suppliers") or [])
        out_rows.append([c["_week"], c["contractID"], tid, buyer, buyer_type(buyer), sup, round(float((c.get("value") or {}).get("amount") or 0), 2),
                         group_of.get(c["_cpv"], ""), c["_cpv"], c.get("status") or "", ttl[:1000],
                         1 if is_media(group_of.get(c["_cpv"], ""), ttl) else 0])
    out_rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    by_type = defaultdict(lambda: defaultdict(float))
    for r in out_rows:
        if r[11]:
            by_type[r[0][:4]][r[4]] += r[6]
    out = {
        "source": "Prozorro (prozorro.gov.ua): договори за кодами ДК 021 реклами, PR, виробництва відео, теле- й радіопослуг, інформагентств",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "since": a.since,
        "cpv": {g: cs for g, cs in CPV.items()},
        "groups": GROUP_NAMES,
        "fields": ["week", "contractID", "tenderID", "buyer", "buyerType", "suppliers", "amount", "group", "cpv", "status", "title", "media"],
        "contracts": out_rows,
        "byType": {y: {k: round(v, 2) for k, v in d.items()} for y, d in by_type.items()},
        "excluded": excluded,
        "errors": len(errors),
    }
    tmp = a.out + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.out)
    print(f"Медійних договорів: {len(out_rows)} (відсіяно за предметом: {excluded}); помилок {len(errors)}", file=sys.stderr)


if __name__ == "__main__":
    main()
