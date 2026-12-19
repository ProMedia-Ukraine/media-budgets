"""Разовий дослідницький запит до Є-Data: усі платежі платника (ЄДРПОУ) помісячно за період.
Пише JSON зі зведенням за КПК і рядками, що схожі на медійні. Лише читання, ≤1 запит/с.
Запуск: python tools/edata_probe.py --payer 04060708 --from 2025-01 --to 2026-12 --out probe.json"""
import argparse, calendar, json, re, sys, time, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("EDATA_RATE", "1")
import coverage as C  # noqa: E402

MEDIA = re.compile(r"(газет|телеб|телев|радіо|радiо|висвітл|висвiтл|ефір|ефiр|медіа|медiа|публікац|публiкац|ЗМІ|телерад|відеосюж|вiдеосюж|інформаційн\w* послуг|iнформацiйн\w* послуг)", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--payer", required=True, nargs="+")
    ap.add_argument("--from", dest="f", required=True)
    ap.add_argument("--to", required=True)
    ap.add_argument("--out", default="probe.json")
    a = ap.parse_args()
    y, m = map(int, a.f.split("-")); y2, m2 = map(int, a.to.split("-"))
    out = {}
    for payer in a.payer:
        rows = []
        yy, mm = y, m
        while (yy, mm) <= (y2, m2):
            last = calendar.monthrange(yy, mm)[1]
            url = f"{C.API}?payers_edrpous={payer}&startdate={yy}-{mm:02d}-01&enddate={yy}-{mm:02d}-{last:02d}"
            try:
                r = C.http_json(url) or []
            except Exception as e:  # noqa
                print(payer, yy, mm, "помилка", e); r = []
            rows += r
            print(payer, f"{yy}-{mm:02d}", len(r), flush=True)
            mm += 1
            if mm > 12: yy, mm = yy + 1, 1
        by = {}
        for t in rows:
            k = str(t.get("kpk") or "")
            b = by.setdefault(k, {"n": 0, "sum": 0.0, "media": 0, "mediaSum": 0.0})
            b["n"] += 1; b["sum"] += t.get("amount") or 0
            if MEDIA.search((t.get("payment_details") or "") + " " + (t.get("recipt_name") or "")):
                b["media"] += 1; b["mediaSum"] += t.get("amount") or 0
        media = [{k: t.get(k) for k in ("trans_date", "kpk", "kekv", "recipt_name", "recipt_edrpou", "amount", "payment_details")}
                 for t in rows if MEDIA.search((t.get("payment_details") or "") + " " + (t.get("recipt_name") or ""))]
        out[payer] = {"payments": len(rows), "byKpk": by, "mediaLike": media}
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
