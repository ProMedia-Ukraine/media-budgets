#!/usr/bin/env python3
"""
Хто отримує гроші: зводить казначейські платежі Є-Data за програмами 8410/8420 в організації-отримувачі,
категорії витрат і контрагентів, прив'язує до бюджетів (media.json) і до Атласу медіа ПроМедіа (за ЄДРПОУ).

Логіка:
  • Якщо платник — сам медійний заклад (комунальне медіа з казначейським рахунком), то це він витрачає
    отримане фінансування: організація = платник, а платіж розкладаємо на категорії (зарплата, податки, …).
  • Якщо платник — орган влади (рада, адміністрація, департамент, відділ), то він платить комусь за медійні
    послуги (інформаційні послуги, публікації, ефір, моніторинг): організація = отримувач.

Персональних даних не публікуємо: зарплати видно лише фондом оплати праці закладу (банк отримує суму на всіх),
а платежі фізичним особам (не ФОП) не показуємо поіменно.

Запуск:
  python recipients.py --raw edata-raw.json --media ../widget/data/media.json --out ../widget/data/recipients.json
"""
import argparse
import json
import re
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

ATLAS_REGISTRY = "https://atlas.promedia.report/data/registry.json"
ATLAS_MEDIA_URL = "https://atlas.promedia.report/media/{id}"

GOV_RE = re.compile(r"(рада|\bради\b|\bМР\b|адміністрац|адмiнiстрац|адмін\.|управлін|управлiн|\bупр\.|департамент|\bдепарт|\bдеп\.|відділ|вiддiл|виконавч|\bвик\.? ?ком|комітет|комiтет|\bОВА\b|\bРДА\b|\bОДА\b|\bВА\b|міністерств)", re.I)
CATS = [
    ("salary", re.compile(r"(заробіт|заробiт|зарпл|з/п|аванс|відпускн|вiдпускн|лікарнян|лiкарнян|грошов\w* винагород)", re.I)),
    ("taxes", re.compile(r"(пдфо|податок|податку|військов|вiйськов|єсв|єдин\w* соц|внес|збір|збiр|^\*;101)", re.I)),
    ("utilities", re.compile(r"(електро|теплоен|тепло|водопост|водовiд|водовід|газ|комунал|вивіз|вивiз|смітт|смiтт)", re.I)),
    ("rent", re.compile(r"(оренд)", re.I)),
    ("communications", re.compile(r"(зв.язок|телекомун|інтернет|iнтернет|мобільн|мобiльн|ефірн|ефiрн|трансляц|мовлен|супутник)", re.I)),
    ("printing", re.compile(r"(друк|поліграф|полiграф|папір|папiр|розповсюдж|доставк|передплат|укрпошт)", re.I)),
]
# Зрозумілі назви для відомих отримувачів (скорочення з казначейських даних)
DISPLAY_NAMES = {
    "40235671": "ДП «Мультимедійна платформа іномовлення України» (МПІУ: FreeДом, UATV; через нього фінансується телемарафон «Єдині новини»)",
    "23152907": "АТ «НСТУ» (Суспільне Мовлення)",
    "43220275": "Міністерство культури та стратегічних комунікацій (МКСК)",
    "00013936": "Держкомтелерадіо",
    "00063928": "Національна рада з питань телебачення і радіомовлення",
    "00015332": "Укрінформ",
    "21708430": "Телеканал «Рада»",
    "13670848": "Газета «Голос України»",
}
CONTENT_RE = re.compile(r"(телерад|телекан|\bТРК\b|студі[яї]|новини|фільм|\bСЛМ\b|МИ-УКРАЇНА|продакшн|production|media|медіа|медiа)", re.I)
CAT_NAMES = {"content": "Закупівля контенту в телеканалів і студій", "salary": "Зарплата", "taxes": "Податки й внески з зарплати", "utilities": "Комунальні послуги",
             "rent": "Оренда", "communications": "Зв'язок і трансляція", "printing": "Друк і розповсюдження",
             "other": "Інші витрати", "services": "Оплата медійних послуг органами влади"}
BANK_RE = re.compile(r"(банк|ПУМБ|ПРИВАТ|ОЩАД|\bОТП\b|А-БАНК|СЕНС|УНІВЕРСАЛ|УКРЕКСІМ|РАЙФФАЙЗЕН|КРЕДІ|КРЕДО|ІДЕЯ БАНК|ГЛОБУС)", re.I)
# (раніше тут маскувалися ПІБ; з 19.12.2026 показуємо дані Є-Data без змін)
NAME_IN_TEXT = re.compile(r"[А-ЯІЇЄҐ][а-яіїєґ'’`]+\s+[А-ЯІЇЄҐ]\.\s?[А-ЯІЇЄҐ]\.?|[А-ЯІЇЄҐ]\.\s?[А-ЯІЇЄҐ]\.\s?[А-ЯІЇЄҐ][а-яіїєґ'’`]+")
FULLNAME_RE = re.compile(r"^[А-ЯІЇЄҐA-Z][а-яіїєґ'’`-]+\s+[А-ЯІЇЄҐ][а-яіїєґ'’`-]+\s+[А-ЯІЇЄҐ][а-яіїєґ'’`-]+$|^[А-ЯІЇЄҐ'’`-]{2,}\s+[А-ЯІЇЄҐ'’`-]{2,}\s+[А-ЯІЇЄҐ'’`-]{2,}$")
ORG_MARK = re.compile(r"(\b(ТОВ|ПП|ПАТ|ПРАТ|АТ|КП|ДП|ГО|БО|ТзОВ|ФОП|ФО-П)\b|[Фф]іл[іi]я|[Уу]правлін|[Рр]ада\b|[Цц]ентр|[Кк]омпан|[Рр]едакц|\")")
PERSON_RE_OLD = None
PERSON_RE = re.compile(r"^(?!ФОП|Ф\.?О\.?П\.?)[А-ЯІЇЄҐ][а-яіїєґ'’]+\s+[А-ЯІЇЄҐ]\.?\s*[А-ЯІЇЄҐ]\.?$")


def is_person(name: str) -> bool:
    n = (name or "").strip()
    return bool(PERSON_RE.match(n)) or (bool(FULLNAME_RE.match(n)) and not ORG_MARK.search(n))


def category(details: str) -> str:
    d = details or ""
    for key, rx in CATS:
        if rx.search(d):
            return key
    return "other"


MEDIA_RE = re.compile(r"(телерад|телеба|радіо|радiо|редакц|газет|\bТРК\b|\bТРО\b|\bТРА\b|медіа|медiа|мовлен|телест|телекомпан|інформагентств|iнформагентств|видавн)", re.I)
TAXREC_RE = re.compile(r"(^ГУК\b|^ГУК |казначейств|\bДПС\b|податков|пенсійн|пенсiйн|\bУДКСУ\b)", re.I)


def is_gov(name: str) -> bool:
    n = name or ""
    return bool(GOV_RE.search(n)) and not MEDIA_RE.search(n)


def clean_name(n: str) -> str:
    return re.sub(r"\s+", " ", (n or "").replace("``", '"').replace("`", "'")).strip()


FOP_RE = re.compile(r"^(фізична\s+особа\s*[-–—]?\s*підприємець|фiзична\s+особа\s*[-–—]?\s*пiдприємець|фо\s*[-–]\s*п|фоп|ф\.о\.п\.?|фізособа[-\s]*підприємець)\s*", re.I)


def person_key(n: str) -> str:
    """Ключ для отримувача з прихованим кодом: однакове написання ПІБ незалежно від «ФОП»/«Фізична особа-підприємець»,
    регістру й латинських «i» (фактчек GPT-6, 20.12.2026: одна людина розпадалася на два записи)."""
    s = FOP_RE.sub("ФОП ", clean_name(n))
    return re.sub(r"\s+", " ", s.replace("i", "і").replace("I", "І")).strip().lower()


def load_atlas():
    try:
        req = urllib.request.Request(ATLAS_REGISTRY, headers={"User-Agent": "ProMedia-media-budgets/1.0"})
        with urllib.request.urlopen(req, timeout=180) as r:
            reg = json.loads(r.read())
    except Exception as e:  # noqa
        print(f"Атлас недоступний: {e}", file=sys.stderr)
        return {}
    ent = {k: v for k, v in reg.get("entities", {}).items() if v.get("basis") == "code" and v.get("code")}
    by_code = defaultdict(list)
    for m in reg.get("media", []):
        for eid in m.get("entities", []):
            e = ent.get(eid)
            if e:
                nm = re.split(r",| та графічн| частково| на фоні", (m.get("names") or [""])[0])[0].strip()
                by_code[e["code"].zfill(8)].append({"id": m["id"], "name": nm})
    # Картки Атласу мають власні ідентифікатори, і кілька записів реєстру однієї компанії зведено в одну картку:
    # переводимо на картки, що справді існують, без дублікатів (atlas_links.py).
    try:
        from atlas_links import remap
        by_code = defaultdict(list, {c: remap(v) for c, v in by_code.items()})
        by_code = defaultdict(list, {c: v for c, v in by_code.items() if v})
    except Exception as ex:  # noqa
        print(f"Довідник карток Атласу недоступний: {ex}", file=sys.stderr)
    return by_code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs="+", required=True)
    ap.add_argument("--media", default="../widget/data/media.json")
    ap.add_argument("--out", default="../widget/data/recipients.json")
    ap.add_argument("--details-dir", help="куди записати детальні файли організацій (усі платежі, крім зарплати й податків)")
    ap.add_argument("--state", help="режим держбюджету: state.json (прив'язка до програм КПКВК замість місцевих бюджетів)")
    args = ap.parse_args()

    tx = []
    for p in args.raw:
        tx += json.load(open(p, encoding="utf-8"))["transactions"]
    seen, uniq = set(), []
    for t in tx:
        if t["id"] not in seen:
            seen.add(t["id"]); uniq.append(t)
    tx = uniq
    if args.state:
        st = json.load(open(args.state, encoding="utf-8"))
        budget_info = {p["code"]: {"code": p["code"], "name": p["name"], "region": "Державний бюджет",
                                   "years": {y: {"monthly": v["monthly"]} for y, v in p["years"].items()}} for p in st["programs"]}
        media = {"budgets": list(budget_info.values())}
    else:
        media = json.load(open(args.media, encoding="utf-8"))
        budget_info = {b["code"]: b for b in media["budgets"]}
        for c, name, region, kind in media.get("noSpend", []):
            budget_info[c] = {"code": c, "name": name, "region": region, "kind": kind}
    atlas = load_atlas()

    orgs = {}
    def org(edrpou, name):
        if not edrpou.strip("0").isdigit():  # Казначейство маскує код ФОП/фізосіб — групуємо за назвою
            edrpou = "name:" + person_key(name)
        o = orgs.get(edrpou)
        if not o:
            o = orgs[edrpou] = {"edrpou": edrpou, "names": defaultdict(int), "role": defaultdict(int),
                                "budgets": defaultdict(float), "years": defaultdict(lambda: {"total": 0.0, "cats": defaultdict(float), "monthly": [0.0] * 12}),
                                "counterparties": defaultdict(lambda: {"name": "", "amount": 0.0, "n": 0}),
                                "payers": defaultdict(lambda: {"name": "", "amount": 0.0})}
        o["names"][clean_name(name)] += 1
        return o

    budget_check = defaultdict(float)  # (budgetCode, year) -> сума платежів
    budget_month = defaultdict(lambda: [0.0] * 12)  # (budgetCode, year) -> помісячно, для звірки за однакові місяці
    for t in tx:
        amt = float(t["amount"] or 0)
        y = t["trans_date"][:4]
        m = int(t["trans_date"][5:7]) - 1
        bc = (t.get("kpk") if args.state else t.get("budgetCode")) or ""
        budget_check[(bc, y)] += amt
        budget_month[(bc, y)][m] += amt
        payer, pname = (t["payer_edrpou"] or "").zfill(8), t["payer_name"] or ""
        rec, rname = (t["recipt_edrpou"] or "").zfill(8), t["recipt_name"] or ""
        if is_gov(pname) and rec and rec != payer and not TAXREC_RE.search(rname) and not BANK_RE.search(rname):
            o = org(rec, rname)
            o["role"]["service"] += amt
            cat = "services"
            pp = o["payers"][payer]; pp["name"] = clean_name(pname); pp["amount"] += amt
        else:
            o = org(payer, pname)
            o["role"]["media"] += amt
            cat = category(t.get("payment_details"))
            if cat == "other" and BANK_RE.search(rname):
                cat = "salary"  # перерахування на банк — зарплатні картки працівників
            if cat == "other" and TAXREC_RE.search(rname):
                cat = "taxes"
            if cat == "other" and CONTENT_RE.search(rname):
                cat = "content"
            if cat not in ("salary", "taxes") and rec != payer and not BANK_RE.search(rname):
                cp_name = clean_name(rname)
                # Код фізособи Казначейство приховує («xxxxxxxxxx»): групуємо таких отримувачів за іменем,
                # інакше різні люди зливаються в одного (фактчек GPT-6, 20.12.2026: сигнали signal-01, signal-08).
                rec_key = rec if (rec or "").strip().strip("0").isdigit() else "name:" + person_key(rname)
                cp = o["counterparties"][rec_key]; cp["name"] = cp_name; cp["amount"] += amt; cp["n"] += 1
        yd = o["years"][y]
        yd["total"] += amt; yd["cats"][cat] += amt; yd["monthly"][m] += amt
        if cat == "services":
            yd.setdefault("svcMonthly", [0.0] * 12)[m] += amt
        o.setdefault("kekv", defaultdict(float))[(y, str(t.get("kekv") or ""))] += amt
        if True:  # усі платежі, як їх публікує Є-Data, включно з зарплатними, податковими й виплатами фізособам
            # контрагент — інша сторона платежу: для надавача послуг це платник, для інших — отримувач
            cp = clean_name(pname) if cat == "services" else clean_name(rname)
            det = re.sub(r"^[*0-9/;,\s]*(\d{7}[;,]\s*\d{4}[;,]?)?\s*", "", t.get("payment_details") or "")
            # [дата, контрагент, сума, КЕКВ, категорія, призначення, id платежу в Є-Data, ЄДРПОУ платника, ЄДРПОУ отримувача]
            o.setdefault("pay", []).append([t["trans_date"][:10], cp, round(amt, 2), str(t.get("kekv") or ""), CAT_NAMES.get(cat, cat), det[:200],
                                            t.get("id"), (t.get("payer_edrpou") or ""), (t.get("recipt_edrpou") or "")])
        o["budgets"][bc] += amt

    out_orgs = []
    for e, o in orgs.items():
        name = DISPLAY_NAMES.get(e) or max(o["names"].items(), key=lambda kv: kv[1])[0]
        budgets = sorted(o["budgets"].items(), key=lambda kv: -kv[1])
        main_bc = budgets[0][0] if budgets else ""
        bi = budget_info.get(main_bc, {})
        years = {}
        spender = o["role"]["service"] <= o["role"]["media"]
        for y, yd in o["years"].items():
            cats, monthly, total, received = dict(yd["cats"]), list(yd["monthly"]), yd["total"], 0.0
            if spender and cats.get("services"):
                # Організація, яка сама витрачає кошти програм 8410/8420, інколи ще й отримує платежі від органів влади
                # за тими самими програмами. Ці надходження показуємо окремо й не додаємо до її видатків, інакше одні й ті
                # самі гроші порахувалися б двічі: коли їх заплатили організації і коли вона їх витратила.
                received = cats.pop("services")
                total -= received
                monthly = [a - b for a, b in zip(monthly, yd.get("svcMonthly", [0.0] * 12))]
            last = max([i for i, v in enumerate(monthly) if abs(v) > 0.005] or [0]) + 1
            years[y] = {"total": round(total, 2), "cats": {k: round(v, 2) for k, v in cats.items() if abs(v) >= 0.01},
                        "monthly": [round(v, 2) for v in monthly[:last]]}
            if received:
                years[y]["received"] = round(received, 2)
        cps = sorted(o["counterparties"].values(), key=lambda c: -c["amount"])[:12]
        payers = sorted(o["payers"].values(), key=lambda c: -c["amount"])[:8]
        out_orgs.append({
            "edrpou": e, "name": name, "masked": e.startswith("name:"),
            # Роль стверджуємо лише тоді, коли її доводять дані: «медіа» — якщо організація є в Атласі медіа
            # або це прямо видно з назви (редакція, телерадіокомпанія тощо). Інакше — нейтральне «платник за
            # програмами медіа» (це може бути й орган влади): здогадок із назви про роль не робимо.
            "role": ("service" if o["role"]["service"] > o["role"]["media"] else
                     "media" if (atlas.get(e) or MEDIA_RE.search(name)) else "payer"),
            "region": bi.get("region"), "budget": main_bc, "budgetName": bi.get("name"),
            "budgets": [b for b, _ in budgets[:5]],
            "years": years,
            "counterparties": [{"name": c["name"], "amount": round(c["amount"], 2), "n": c["n"]} for c in cps if c["amount"] > 0],
            "counterpartiesTotal": round(sum(c["amount"] for c in o["counterparties"].values() if c["amount"] > 0), 2),
            "payers": [{"name": p["name"], "amount": round(p["amount"], 2)} for p in payers],
            "atlas": [] if e.startswith("name:") else [{"id": a["id"], "name": a["name"], "city": a.get("city"), "url": a.get("url") or ATLAS_MEDIA_URL.format(id=a["id"])} for a in atlas.get(e, [])][:5],
        })
    out_orgs.sort(key=lambda o: -sum(y["total"] for y in o["years"].values()))
    if args.details_dir:
        import os, hashlib
        os.makedirs(args.details_dir, exist_ok=True)
        for oo in out_orgs:
            src = orgs.get(oo["edrpou"]) or {}
            pays = sorted(src.get("pay", []), key=lambda p: (p[0]), reverse=True)[:20000]
            kek = defaultdict(dict)
            for (y, k), v in (src.get("kekv") or {}).items():
                kek[y][k] = round(v, 2)
            fid = hashlib.md5(oo["edrpou"].encode()).hexdigest()[:12] if oo["edrpou"].startswith("name:") else oo["edrpou"]
            oo["detail"] = fid
            with open(os.path.join(args.details_dir, fid + ".json"), "w", encoding="utf-8") as f:
                json.dump({"edrpou": oo["edrpou"], "name": oo["name"], "kekv": kek, "payments": pays,
                           "paymentsTotal": len(src.get("pay", []))}, f, ensure_ascii=False, separators=(",", ":"))

    # Звірка з «Відкритим бюджетом» по кожному бюджету
    check = []
    for b in media["budgets"]:
        for y, s in b["years"].items():
            ob = sum(s["monthly"])
            ed = budget_check.get((b["code"], y), 0.0)
            if ob or ed:
                check.append({"budget": b["code"], "year": y, "openbudget": round(ob, 2), "edata": round(ed, 2),
                              "edataMonthly": [round(v, 2) for v in budget_month.get((b["code"], y), [0.0] * 12)]})

    payload = {
        "source": "Є-Data (api.spending.gov.ua), казначейські платежі за програмами 8410 і 8420; Атлас медіа ПроМедіа",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "categories": CAT_NAMES,
        "orgs": out_orgs,
        "check": check,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Організацій: {len(out_orgs)}, з Атласу: {sum(1 for o in out_orgs if o['atlas'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
