#!/usr/bin/env python3
"""
Автоматичні «сигнали для перевірки» з уже зібраних даних (нових запитів не робить).

Сигнал — це відхилення від звичного, яке варто перевірити журналістові, а не висновок про порушення.
Кожен сигнал має тип, суму, пояснення простими словами й посилання на бюджет, організацію чи програму.

Правила:
  yoy          різка зміна видатків бюджету / програми рік до року (порівнюємо однакові місяці)
  plan         великий розрив між планом і фактом закритого року
  december     грудневий сплеск: понад третину річних видатків у грудні
  concentration один отримувач забирає понад половину коштів платника
  new          новий великий отримувач (торік нуль)
  split        серія платежів одному отримувачеві трохи нижче порогу відкритих торгів (200 тис. грн)
  person       великі виплати фізособам з призначенням «допомога», «компенсація», «відшкодування», «відпускні» тощо

  python signals.py --data ../widget/data --out ../widget/data/signals.json
"""
import argparse
import glob
import json
import os
import re
from collections import defaultdict
from datetime import date, datetime, timezone

ORG_MARK = re.compile(r"(\b(ТОВ|ТзОВ|ПП|ПАТ|ПрАТ|ПРАТ|АТ|КП|ДП|КНП|КЗ|ГО|БО|ФОП|ФО-П|ФГ|СГ|ОСББ|ВАТ|ЗАТ|ДУ|НУ|ДНТ|ТРК|МПП|ВП)\b|"
                      r"[Рр]едакц|банк|БАНК|\"|«|рада|управлін|департамент|відділ|казнач|фонд|центр|служб|інспекц|агенц|компан|"
                      r"підприєм|товариств|установ|заклад|академ|універс|інститут|лікарн|школ)", re.I)
PERSON_PAY = re.compile(r"(допомог|компенсац|вiдшкод|відшкод|відпускн|вiдпускн|алiмент|аліментi|аліменти|матеріальн|матерiальн|"
                        r"оздоровч|вихідн\w* допомог|премі|премi|винагород)", re.I)
TENDER = 200000            # поріг, з якого послуги закуповують через відкриті торги, грн
YOY_CHANGE = 35            # % — різка зміна рік до року
CONCENTRATION = 0.5        # частка одного отримувача
DECEMBER_SHARE = 0.33      # частка грудня в річних видатках
DECEMBER_MIN = 1e6         # мінімальна сума грудня
PLAN_LOW = 0.6             # виконано менше цієї частки плану
PLAN_HIGH = 1.02           # витрачено більше плану
SPLIT_LOW = 150000         # нижня межа «трохи нижче порогу»
SPLIT_COUNT = 3            # скільки таких платежів
SPLIT_DAYS = 90            # за скільки днів
SPLIT_CONTRACTS = 3        # за скількома різними договорами
PERSON_SPECIAL = 50000     # мінімальна сума виплати фізособі з призначенням «допомога» тощо
PERSON_ANY = 300000        # мінімальна сума будь-якого одного платежу фізособі
MIN_BUDGET = 2e6           # мінімальна сума для сигналів про бюджети
MIN_PAY = 1e6              # мінімальна сума для сигналів про платників і отримувачів
CONTRACT = re.compile(r"(?:дог\w*\.?|договор\w*|д-р)\s*№?\s*([\w/.-]*\d[\w/.-]*)", re.I)

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipients import is_person, BANK_RE  # noqa: E402
LABOR_PAY = re.compile(r"(зарплат|заробітн|заробiтн|відпускн|вiдпускн|лікарнян|лiкарнян|оплат\w* праці|оплат\w* працi)", re.I)


def ld(path):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None


def pct(a, b):
    return (a - b) / b * 100 if b else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../widget/data")
    ap.add_argument("--out", default="../widget/data/signals.json")
    ap.add_argument("--min-budget", type=float, default=MIN_BUDGET, help="мінімальна сума для сигналів про бюджети")
    ap.add_argument("--min-pay", type=float, default=MIN_PAY, help="мінімальна сума для сигналів про платників/отримувачів")
    a = ap.parse_args()
    D = a.data
    sig = []
    media, state = ld(f"{D}/media.json"), ld(f"{D}/state.json")
    recips, cov, covs = ld(f"{D}/recipients.json"), ld(f"{D}/coverage.json"), ld(f"{D}/coverage-state.json")

    def add(kind, title, text, amount, **kw):
        sig.append({"type": kind, "title": title, "text": text, "amount": round(amount, 2), **kw})

    # --- бюджети й програми: рік до року, план, грудень
    def series(items, level):
        lm = {int(k): v for k, v in (items["lastMonth"]).items()}
        years = sorted(lm)
        for it in items["budgets" if level == "local" else "programs"]:
            ys = it["years"]
            name = it["name"]
            ref = {"level": level, "code": it["code"], "region": it.get("region")}
            for y in years[1:]:
                cur, prev = ys.get(str(y)), ys.get(str(y - 1))
                if not cur or not prev:
                    continue
                L = lm[y]
                c = sum(cur["monthly"][:L]); p = sum(prev["monthly"][:L])
                if max(c, p) < a.min_budget:
                    continue
                ch = pct(c, p)
                if level == "state" and (c == 0 or p == 0):
                    continue  # коди програм держбюджету перенумеровують при реорганізаціях
                if p > 0 and ch is not None and abs(ch) >= YOY_CHANGE:
                    per = f"за {L} міс." if L < 12 else "за рік"
                    add("yoy", f"{name}: {'+' if ch > 0 else ''}{ch:.0f}% {per} {y} проти {y - 1}",
                        f"Видатки на медіа {per} {y}: {c/1e6:.2f} млн грн, за той самий період {y - 1}: {p/1e6:.2f} млн грн (за звітами бюджетів). Поріг сигналу: зміна щонайменше на {YOY_CHANGE}% і бюджет від {a.min_budget/1e6:.0f} млн грн.",
                        abs(c - p), year=y, change=round(ch, 1), **ref)
                elif p > 0 and c == 0:
                    add("yoy", f"{name}: видатки припинилися у {y}", f"У {y - 1} за цей період — {p/1e6:.1f} млн грн, у {y} — нуль.", p, year=y, change=-100, **ref)
            for y in years:
                cur = ys.get(str(y))
                if not cur or lm[y] < 12:
                    continue
                f, pl = cur.get("fact", 0), cur.get("plan", 0)
                if pl >= a.min_budget and f < PLAN_LOW * pl:
                    add("plan", f"{name}: виконано {f/pl*100:.0f}% плану {y}", f"Річний план зі змінами {pl/1e6:.2f} млн грн, касово витрачено {f/1e6:.2f} млн грн. Поріг сигналу: менше {PLAN_LOW:.0%} плану, план від {a.min_budget/1e6:.0f} млн грн.", pl - f, year=y, **ref)
                if f >= a.min_budget and pl > 0 and f > PLAN_HIGH * pl:
                    add("plan", f"{name}: витрачено більше за план {y}", f"Річний план зі змінами {pl/1e6:.2f} млн грн, касово витрачено {f/1e6:.2f} млн грн. Поріг сигналу: понад {PLAN_HIGH:.0%} плану.", f - pl, year=y, **ref)
                dec = (cur["monthly"] + [0] * 12)[11]
                if f >= a.min_budget and dec >= DECEMBER_SHARE * f and dec >= DECEMBER_MIN:
                    add("december", f"{name}: {dec/f*100:.0f}% річних видатків {y} — у грудні",
                        f"У грудні {y} витрачено {dec/1e6:.2f} млн грн з {f/1e6:.2f} млн грн за рік (за звітами бюджетів). Поріг сигналу: грудень — щонайменше {DECEMBER_SHARE:.0%} річних видатків і від {DECEMBER_MIN/1e6:.0f} млн грн. Сам сплеск не доводить порушень: причиною можуть бути й графік оплат за договорами.",
                        dec, year=y, **ref)

    if media:
        series(media, "local")
    if state:
        series(state, "state")

    # --- отримувачі: концентрація й нові великі
    payer_map = defaultdict(lambda: defaultdict(float))  # (payer, region) -> recipient -> amount (за 2 роки)
    rec_years = []
    asof = ((recips or {}).get("generatedAt") or "")[:10]
    per = f"за 1.01.2025–{'.'.join(reversed(asof.split('-')))}" if asof else "за 2025–2026 роки"
    if recips:
        for o in recips["orgs"]:
            if o["role"] == "service":
                for p in o.get("payers") or []:
                    payer_map[(p["name"], o.get("region"))][(o["name"], o.get("edrpou"))] += p["amount"]
                rec_years.append((o["name"], o.get("edrpou"), o.get("region"), {y: v["total"] for y, v in o["years"].items()}))
            elif o["role"] in ("media", "payer"):
                cps = o.get("counterparties") or []
                tot = o.get("counterpartiesTotal") or sum(c["amount"] for c in cps)
                if cps and tot >= a.min_pay and cps[0]["amount"] >= CONCENTRATION * tot:
                    add("concentration", f"{o['name']}: {cps[0]['amount']/tot*100:.0f}% оплат послуг — одному підряднику",
                        f"{per.capitalize()} медіа заплатило стороннім підрядникам {tot/1e6:.2f} млн грн (за програмами 8410/8420, без зарплат, податків і банків), з них {cps[0]['amount']/1e6:.2f} млн грн — {cps[0]['name']} ({cps[0].get('n', '?')} плат.). Поріг сигналу: понад {CONCENTRATION:.0%} і від {a.min_pay/1e6:.0f} млн грн.",
                        cps[0]["amount"], org=o.get("detail") or o.get("edrpou"), region=o.get("region"), level="local")
    if cov:
        for r in cov["recipients"]:
            for p in r.get("payers") or []:
                payer_map[(p["name"], r.get("region"))][(r["name"], r.get("key"))] += p["amount"]
            rec_years.append((r["name"], r.get("key"), r.get("region"), {y: v["total"] for y, v in r["years"].items()}))
    for (payer, region), rs in payer_map.items():
        tot = sum(rs.values())
        (rn, rk), top = max(rs.items(), key=lambda kv: kv[1])
        if tot >= a.min_pay and top >= CONCENTRATION * tot and len(rs) >= 1:
            add("concentration", f"{payer}: {top/tot*100:.0f}% медійних коштів — одному отримувачу",
                f"{payer} ({region}) {per} заплатив медійним отримувачам {tot/1e6:.2f} млн грн, з них {top/1e6:.2f} млн грн — {rn}. Поріг сигналу: понад {CONCENTRATION:.0%} і від {a.min_pay/1e6:.0f} млн грн.",
                top, region=region, level="local", recipient=rk)
    seen_new = set()
    for name, key, region, ys in rec_years:
        for y in sorted(ys):
            prev = ys.get(str(int(y) - 1))
            if prev is not None or str(int(y) - 1) not in {"2025"}:
                pass
            if ys[y] >= a.min_pay and str(int(y) - 1) in ("2025",) and not ys.get(str(int(y) - 1)) and (key, y) not in seen_new:
                seen_new.add((key, y))
                add("new", f"{name}: новий отримувач на {ys[y]/1e6:.1f} млн грн у {y}",
                    f"У {int(y) - 1} році цей отримувач не отримував коштів за медійними статтями, у {y} — {ys[y]/1e6:.2f} млн грн. Поріг сигналу: від {a.min_pay/1e6:.0f} млн грн за рік.",
                    ys[y], year=int(y), region=region, recipient=key, level="local")

    # --- платежі: дроблення й виплати фізособам
    rs = ld(f"{D}/recipients-state.json") or {}
    state_ids = {x.get("detail") for x in rs.get("orgs", [])} | {x.get("edrpou") for x in rs.get("orgs", [])}
    for f in glob.glob(f"{D}/orgs/*.json"):
        o = ld(f)
        o_level = "state" if (os.path.basename(f)[:-5] in state_ids or o.get("edrpou") in state_ids) else "local"
        pays = o.get("payments") or []
        # дроблення: 3+ платежі одному отримувачу за 90 днів у діапазоні 150–200 тис.
        near = defaultdict(list)
        for p in pays:
            if SPLIT_LOW <= p[2] < TENDER and p[1] != o.get("name") and len(p) > 5:
                near[p[1]].append(p)
        for cp, ps in near.items():
            ps.sort(key=lambda p: p[0])
            for i in range(len(ps)):
                win = [q for q in ps[i:] if (date.fromisoformat(q[0]) - date.fromisoformat(ps[i][0])).days <= SPLIT_DAYS]
                contracts = {m.group(1).lower() for q in win for m in [CONTRACT.search(q[5] or "")] if m}
                if len(win) >= SPLIT_COUNT and len(contracts) >= SPLIT_CONTRACTS:
                    s = sum(q[2] for q in win)
                    add("split", f"{o['name']} → {cp}: {len(win)} платежі по 150–200 тис. грн за 90 днів",
                        f"Платежі {', '.join(q[0] for q in win)} на {s/1e6:.2f} млн грн разом. Кожен трохи нижче порогу {TENDER//1000} тис. грн, з якого послуги треба закуповувати через відкриті торги. Варто перевірити, чи не поділено одну закупівлю. Поріг сигналу: щонайменше {SPLIT_COUNT} платежі по {SPLIT_LOW//1000}–{TENDER//1000} тис. грн за {SPLIT_DAYS} днів за {SPLIT_CONTRACTS}+ різними договорами.",
                        s, org=o.get("edrpou"), level="local", contracts=len(contracts))
                    break
        # фізособи
        for p in pays:
            cp, amt, det = p[1], p[2], p[5] if len(p) > 5 else ""
            if amt < PERSON_SPECIAL or ORG_MARK.search(cp or "") or not is_person(cp or ""):
                continue
            # Не фізособа: 8-значний код ЄДРПОУ отримувача означає юридичну особу (банк, компанію) —
            # напр. зарплата, перерахована на ПриватБанк для карток працівників, або ТОВ, чия назва схожа на ПІБ.
            rcode = (p[8] if len(p) > 8 else "") or ""
            if BANK_RE.search(cp or "") or len(rcode.strip()) == 8:
                continue
            # Звичайні трудові виплати працівнику (зарплата, відпускні, лікарняні) не сигналимо: це не те, що шукаємо,
            # а ім'я працівника в сигналі нічого не додає (рішення Андрія Яніцького після фактчеку 19.12.2026).
            if LABOR_PAY.search(det or ""):
                continue
            if PERSON_PAY.search(det or ""):
                add("person", f"{o['name']} → {cp}: {amt/1e3:.0f} тис. грн ({PERSON_PAY.search(det).group(0).lower()}…)",
                    f"Платіж {p[0]} фізособі з призначенням: «{det[:160]}». Поріг сигналу: від {PERSON_SPECIAL/1e3:.0f} тис. грн одним платежем для допомоги, компенсацій, премій чи гонорарів.",
                    amt, org=o.get("edrpou"), level=o_level, date=p[0])
            elif amt >= PERSON_ANY:
                add("person", f"{o['name']} → {cp}: {amt/1e3:.0f} тис. грн одним платежем фізособі",
                    f"Платіж {p[0]}: «{(det or '')[:160]}». Поріг сигналу: від {PERSON_ANY/1e3:.0f} тис. грн одним платежем фізособі.", amt, org=o.get("edrpou"), level=o_level, date=p[0])

    # --- державний рівень: висвітлення/реклама ЦОВів (якщо зібрано)
    if covs:
        for p in covs.get("payers", []):
            tot = sum(v["total"] for v in p["years"].values())
            if tot >= a.min_pay and p.get("recipients"):
                rk, top = p["recipients"][0]
                if top >= CONCENTRATION * tot:
                    rn = next((r["name"] for r in covs["recipients"] if r["key"] == rk), rk)
                    add("concentration", f"{p['name']}: {top/tot*100:.0f}% коштів на медіапослуги — одному отримувачу",
                        f"{p['name']} ({p.get('head') or 'держбюджет'}) заплатив за медійні послуги {tot/1e6:.1f} млн грн, з них {top/1e6:.1f} млн грн — {rn}.",
                        top, level="state", recipient=rk)

    # ранжування: спершу більші суми; дублікати однакових заголовків прибираємо
    uniq, seen = [], set()
    for s in sorted(sig, key=lambda s: -s["amount"]):
        if s["title"] in seen:
            continue
        seen.add(s["title"]); uniq.append(s)
    counts = defaultdict(int)
    for s in uniq:
        counts[s["type"]] += 1
    out = {"generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "note": "Сигнал — відхилення від звичного, яке варто перевірити. Це не висновок про порушення.",
           "counts": counts, "signals": uniq}
    tmp = a.out + ".tmp"
    json.dump(out, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.out)
    print("Сигналів:", len(uniq), dict(counts))


if __name__ == "__main__":
    main()
