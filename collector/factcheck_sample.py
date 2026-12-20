"""Вибірка тверджень для незалежного фактчекера (інша ШІ-модель або людина).

Бере випадкові твердження з опублікованих файлів даних і записує
qa/factcheck/sample.json. У кожному твердженні є значення, яке показує сайт,
і вказівка, де шукати його в першоджерелі. Фактчекер перевіряє лише за
першоджерелами (ТЗ: qa/factcheck/TZ.md).

Порівняння вердиктів: python factcheck_compare.py verdicts.jsonl

Запуск: python factcheck_sample.py --data ../widget/data [--seed 2026-12-19]
"""
import argparse, datetime as dt, json, os, random

TYPES = {  # тип: скільки тверджень
    "budget_total": 16, "budget_program": 8, "state_program": 10,
    "agency_payment": 14, "org_payment": 14, "org_year_total": 6,
    "coverage_payment": 14, "prozorro_contract": 12, "signal": 8, "atlas_link": 8,
}
TOL = {  # допуски, див. ТЗ
    "attribution": "точно (до копійки); сума належить саме цій людині, а не кільком із прихованим кодом",
    "budget_total": "0,5% або 1000 грн", "budget_program": "0,5% або 1000 грн",
    "state_program": "0,5% або 1000 грн", "org_year_total": "1%",
    "agency_payment": "точно (до копійки)", "org_payment": "точно (до копійки)",
    "coverage_payment": "точно (до копійки)", "prozorro_contract": "точно (до копійки)",
    "signal": "правило сигналу виконується за даними першоджерела",
    "atlas_link": "сторінка відкривається й описує це медіа",
}
OB_PROG = {"8410": "Фінансова підтримка медіа (засобів масової інформації)", "8420": "Інші заходи у сфері медіа (засобів масової інформації)"}
OB_PROG_OLD = {"8410": "Фінансова підтримка засобів масової інформації", "8420": "Інші заходи у сфері засобів масової інформації"}  # редакція до 2025 року


def load(data, name):
    p = os.path.join(data, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def money(v):
    return f"{v:,.2f}".replace(",", " ").replace(".", ",") + " грн"


def build(data, seed):
    rnd = random.Random(seed)
    out = []

    def add(t, statement, value, source, how, **extra):
        out.append({"id": f"{t}-{sum(1 for c in out if c['type'] == t) + 1:02d}", "type": t,
                    "statement": statement, "value": value, "tolerance": TOL[t],
                    "source": source, "how": how, **extra})

    def pick(seq, n):
        seq = list(seq)
        return rnd.sample(seq, min(n, len(seq)))

    media = load(data, "media.json")
    if media:
        rows = [(b, y) for b in media["budgets"] for y, v in b["years"].items() if v.get("fact")]
        # стратифікація: обласні, міські великих міст, решта
        strata = [[r for r in rows if r[0]["kind"] == "обласний"], [r for r in rows if r[0]["kind"] != "обласний"]]
        for b, y in pick(strata[0], TYPES["budget_total"] // 2) + pick(strata[1], TYPES["budget_total"] - TYPES["budget_total"] // 2):
            v = b["years"][y]
            lm = v.get("lastMonth", 12)
            add("budget_total", f"{b['name']} (код {b['code']}) у {y} році касово витратив на програми 8410 і 8420 {money(v['fact'])}"
                + (f" (дані за січень–{lm}-й місяць)" if lm < 12 else ""), v["fact"], "openbudget.gov.ua",
                f"Бюджет {b['code']}: localBudgetData, програмна класифікація, програми 8410 і 8420, касове виконання {y} станом на кінець {lm}-го місяця (значення накопичувальні — брати місяць {lm}, а не суму місяців), усі фонди разом, підсумок програми без розбивки за КЕКВ.",
                budget=b["code"], year=y)
        prog_rows = [(b, y, p, a) for b, y in rows for p, a in b["years"][y].get("programs", {}).items() if a]
        for b, y, p, a in pick(prog_rows, TYPES["budget_program"]):
            lm = b["years"][y].get("lastMonth", 12)
            add("budget_program", f"{b['name']} у {y} році касово витратив за програмою {p} («{(OB_PROG_OLD if int(y) <= 2024 else OB_PROG).get(p, p)}») {money(a)}"
                + (f" (дані за січень–{lm}-й місяць)" if lm < 12 else ""),
                a, "openbudget.gov.ua", f"Бюджет {b['code']}: localBudgetData, ТПКВКМБ {p}, касове виконання {y} станом на кінець {lm}-го місяця (накопичувально), усі фонди разом, підсумок програми.",
                budget=b["code"], year=y)

    state = load(data, "state.json")
    if state:
        rows = [(p, y) for p in state["programs"] for y, v in p["years"].items() if v.get("fact")]
        for p, y in pick(rows, TYPES["state_program"]):
            v = p["years"][y]
            lm = (state.get("lastMonth") or {}).get(y, 12)
            add("state_program", f"Програма держбюджету КПКВК {p['code']} («{v.get('name') or p['name']}») у {y} році: касові видатки {money(v['fact'])}"
                + (f" за січень–{lm}-й місяць" if lm < 12 else "") + f"; річний план зі змінами {money(v.get('plan') or 0)}",
                v["fact"], "openbudget.gov.ua", f"api.openbudget.gov.ua/api/public/generalData, державний бюджет, програмна класифікація, КПКВК {p['code']}, рік {y}: касове виконання станом на кінець {lm}-го місяця (накопичувально) і річний план зі змінами, усі фонди. Назву програми можна звірити з довідником KPK за цей рік.",
                code=p["code"], year=y, plan=v.get("plan"))

    names = {}
    ag = load(data, "agencies.json")
    if ag:
        for a in ag.get("agencies", []):
            names[a.get("id")] = a.get("name")
    ag_rows = []
    agdir = os.path.join(data, "agencies")
    if os.path.isdir(agdir):
        for f in sorted(os.listdir(agdir)):
            d = json.load(open(os.path.join(agdir, f), encoding="utf-8"))
            ag_rows += [(d["agency"], p) for p in d["payments"]]
    for agency, p in pick(ag_rows, TYPES["agency_payment"]):
        date, rec, amt, kekv, kpk, payer = p[:6]
        pe = p[8] if len(p) > 8 else None
        add("agency_payment", f"{date} {payer} заплатив отримувачу «{rec}» {money(amt)} (КПКВК {kpk}, КЕКВ {kekv}); це один із платежів відомства, які сайт показує повністю в розділі відомств, не лише медійних програм",
            amt, "api.spending.gov.ua",
            (f"transactions/?payers_edrpous={pe}&startdate={date}&enddate={date}" if pe else
             f"Платежі КПКВК {kpk} за {date}: transactions/?kpk={kpk}&startdate={date}&enddate={date}")
            + "; знайти платіж із цим отримувачем і сумою.", date=date, kpk=kpk, payer_edrpou=pe,
            recipient_edrpou=p[9] if len(p) > 9 else None, payment_id=p[7] if len(p) > 7 else None)

    rec = load(data, "recipients.json")
    orgs = {o["edrpou"]: o for o in (rec or {}).get("orgs", [])}
    pay_rows = []
    for e, o in orgs.items():
        if not o.get("detail") or o.get("masked"):
            continue
        f = os.path.join(data, "orgs", o["detail"] + ".json")
        if os.path.exists(f):
            d = json.load(open(f, encoding="utf-8"))
            pay_rows += [(o, p) for p in d["payments"][:3000]]
    for o, p in pick(pay_rows, TYPES["org_payment"]):
        date, cp, amt, kekv = p[:4]
        if o["role"] == "service":
            st = f"{date} «{cp}» заплатив організації {o['name']} (ЄДРПОУ {o['edrpou']}) {money(amt)}"
            q = f"transactions/?recipt_edrpous={o['edrpou']}&startdate={date}&enddate={date}"
        else:
            st = f"{date} {o['name']} (ЄДРПОУ {o['edrpou']}) заплатив «{cp}» {money(amt)} (КЕКВ {kekv})"
            q = f"transactions/?payers_edrpous={o['edrpou']}&startdate={date}&enddate={date}"
        add("org_payment", st, amt, "api.spending.gov.ua", q + "; знайти платіж із цим контрагентом і сумою.",
            edrpou=o["edrpou"], date=date)

    tot_rows = [(o, y, v["total"]) for o in orgs.values() if o.get("role") == "media" and not o.get("masked")
                for y, v in o["years"].items() if v.get("total") and v["total"] < 3e7]
    for o, y, t in pick(tot_rows, TYPES["org_year_total"]):
        lm = (media or {}).get("lastMonth", {}).get(y, 12) if media else 12
        add("org_year_total", f"{o['name']} (ЄДРПОУ {o['edrpou']}) у {y} році провів платежів через Казначейство за програмами 8410 і 8420 (медіа) на {money(t)}",
            t, "api.spending.gov.ua",
            f"Сума платежів, де payers_edrpous={o['edrpou']} і КПК закінчується на 8410 або 8420, за {y} рік (запитувати помісячно). Для медіа-організацій, які отримують кошти від органів влади, надходження показано окремо й сюди не входять.",
            edrpou=o["edrpou"], year=y)

    cov_rows = []
    cov = load(data, "coverage.json")
    for r in (cov or {}).get("recipients", []):
        for ex in r.get("examples", []):
            cov_rows.append(("local", r, ex["date"], ex["payer"], ex["amount"], ex["details"], ex.get("payerCode"), ex.get("id"), None))
    covs = load(data, "coverage-state.json")
    for r in (covs or {}).get("recipients", []):
        for ex in r.get("examples", []):
            cov_rows.append(("state", r, ex[0], ex[1], ex[2], ex[3], ex[6] if len(ex) > 6 else None, ex[5] if len(ex) > 5 else None, ex[4] if len(ex) > 4 else None))
    for lvl, r, date, payer, amt, det, pe, pid, why in pick([c for c in cov_rows if c[6] or str(c[1].get("key", "")).isdigit()], TYPES["coverage_payment"]):
        kind = "замовлення контенту (фільми, програми, відео)" if lvl == "state" and why == "content" else "висвітлення діяльності або рекламу"
        add("coverage_payment", f"{date} {payer} заплатив «{r['name']}» {money(amt)}; сайт відносить цей платіж до видатків органів влади на {kind}",
            amt, "api.spending.gov.ua",
            (f"transactions/?recipt_edrpous={r['key']}&startdate={date}&enddate={date}" if str(r.get("key", "")).isdigit() else
             f"transactions/?payers_edrpous={pe}&startdate={date}&enddate={date}")
            + (f"; id платежу в Є-Data: {pid}" if pid else "") + (f"; ЄДРПОУ платника: {pe}" if pe else "")
            + ". Перевірити суму й платника, а потім оцінити за призначенням платежу, чи це медійні витрати за визначенням із методології (окреме поле media_fit)."
            + (" Це платіж органу державної влади з програм керівництва чи інформаційної політики (див. методологію, 4.2)." if lvl == "state" else ""),
            date=date, purpose=det, level=lvl, payment_id=pid, payer_edrpou=pe)

    pz = load(data, "prozorro.json")
    if pz:
        fields = pz["fields"]
        rows = [dict(zip(fields, c)) for c in pz["contracts"]]
        for c in pick(rows, TYPES["prozorro_contract"]):
            add("prozorro_contract", f"Договір {c['contractID']} (закупівля {c['tenderID']}): замовник «{c['buyer']}», постачальник «{', '.join(c['suppliers']) if isinstance(c['suppliers'], list) else c['suppliers']}», сума {money(c['amount'])}, CPV {c['cpv']}, статус «{c['status']}», предмет «{(c.get('title') or '')[:400]}»",
                c["amount"], "prozorro.gov.ua", f"prozorro.gov.ua/api/tenders/{c['tenderID']}/summary → внутрішній id → public-api.prozorro.gov.ua/api/2.5/tenders/<id>/contracts → договір {c['contractID']}. Статус брати з самого договору (у тілі закупівлі він може бути застарілим). Сума — value.amount договору (з ПДВ, якщо valueAddedTaxIncluded=true). Предмет — назва закупівлі (title).",
                contractID=c["contractID"], tenderID=c["tenderID"])

    sg = load(data, "signals.json")
    if sg:
        for s in pick(sg["signals"], TYPES["signal"]):
            add("signal", f"Сигнал «{s['type']}»: {s['title']}. {s.get('text', '')}", s.get("amount"),
                "openbudget.gov.ua / api.spending.gov.ua / prozorro.gov.ua",
                "Перерахувати показник сигналу з першоджерела. Правила сигналів описано в методології, розділ «Сигнали».",
                signal=s)

    at_rows = [(o, a) for o in orgs.values() for a in (o.get("atlas") or []) if a.get("url")]
    for o, a in pick(at_rows, TYPES["atlas_link"]):
        add("atlas_link", f"Організація {o['name']} (ЄДРПОУ {o['edrpou']}) пов'язана з карткою Атласу медіа «{a.get('name') or a['id']}»" + (f" ({a['city']})" if a.get("city") else ""),
            a["url"], "atlas.promedia.report",
            f"Картка {a['url']} рендериться JavaScript; її дані — у atlas.promedia.report/data/brand-buckets/<перший символ після «atlas-»>.json (запис з цим id, поле entities[].code — ЄДРПОУ власника). Перевірити, що запис існує і ЄДРПОУ збігається.",
            edrpou=o["edrpou"])

    # Постійні контрольні твердження (не випадкові): виправлення злиття різних людей за прихованим кодом
    # (фактчек GPT-6, 19–20.12.2026). Перевіряються в кожній вибірці на тому самому зрізі.
    if rec:
        for payer_code, needle, payer_label in (("13996018", "терешенок", "КП «ТРК «Акцент»"), ("38694489", "миронов", "Управління інформаційної діяльності та комунікацій з громадськістю Миколаївської ОДА")):
            for o in rec.get("orgs", []):
                if needle in o["name"].lower() and o.get("role") == "service":
                    tot = sum(v["total"] for v in o["years"].values())
                    add("attribution", f"{payer_label} (ЄДРПОУ {payer_code}) за 2025–2026 роки заплатив отримувачу «{o['name']}» (код прихований) {money(tot)}", tot,
                        "api.spending.gov.ua", f"Усі платежі payers_edrpous={payer_code} за 2025–2026 (поквартально); відібрати рядки, де ПІБ отримувача — ця людина (варіанти «ФОП» / «Фізична особа-підприємець»), і скласти суми. Рядки інших людей з тією ж маскою коду не враховувати.",
                        payer_edrpou=payer_code)
            for o in rec.get("orgs", []):
                if o.get("edrpou") == payer_code:
                    for c in o.get("counterparties") or []:
                        if needle in c["name"].lower():
                            add("attribution", f"{payer_label} (ЄДРПОУ {payer_code}) за 2025–2026 роки заплатив «{c['name']}» {money(c['amount'])} ({c['n']} платежів)", c["amount"],
                                "api.spending.gov.ua", f"Усі платежі payers_edrpous={payer_code} за 2025–2026 (поквартально); скласти платежі саме цій людині. Рядки інших людей з тією ж маскою коду не враховувати.",
                                payer_edrpou=payer_code)
    rnd.shuffle(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    ap.add_argument("--seed", default=dt.date.today().isoformat())
    ap.add_argument("--out", default="qa/factcheck/sample.json")
    a = ap.parse_args()
    claims = build(a.data, a.seed)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"seed": a.seed, "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "tz": "qa/factcheck/TZ.md", "n": len(claims), "claims": claims},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    by = {}
    for c in claims:
        by[c["type"]] = by.get(c["type"], 0) + 1
    print(len(claims), by)


if __name__ == "__main__":
    main()
