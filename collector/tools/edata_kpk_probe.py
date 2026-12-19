"""Перевірка повноти відповіді Є-Data на запит за КПК і днем: скільки рядків повертає API,
чи є серед них потрібний платник, і чи збігається з запитом за платником. Лише читання."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("EDATA_RATE", "1")
import coverage as C  # noqa: E402

CASES = [("0110180", "2025-03-14", "04060708"), ("0110180", "2025-10-17", "04060708"), ("0110150", "2025-03-14", "04060708"), ("0110180", "2026-06-29", "26269892"), ("0110150", "2026-10-29", "04060708"), ("0210180", "2025-05-14", "04060708")]
out = []
for kpk, day, payer in CASES:
    a = C.http_json(f"{C.API}?startdate={day}&enddate={day}&kpk={kpk}") or []
    b = C.http_json(f"{C.API}?startdate={day}&enddate={day}&payers_edrpous={payer}") or []
    bk = [x for x in b if str(x.get("kpk")) == kpk]
    ids_a = {x.get("id") for x in a}
    broad = [x.get("id") for x in a if C.BROAD.search((x.get("payment_details") or "") + " " + (x.get("recipt_name") or ""))]
    out.append({"broadIds": broad, "kpk": kpk, "day": day, "rowsByKpk": len(a), "payerRowsInKpkQuery": sum(1 for x in a if x.get("payer_edrpou") == payer),
                "payerRowsByPayerQuery": len(bk), "missing": sum(1 for x in bk if x.get("id") not in ids_a),
                "kpkValuesInKpkQuery": sorted({str(x.get("kpk")) for x in a})[:10], "budgetsInKpkQuery": len({x.get("budgetCode") for x in a}),
                "sampleKeys": sorted(a[0].keys()) if a else []})
    print({k: v for k, v in out[-1].items() if k not in ('broadIds', 'sampleKeys')}, 'broad', len(broad), flush=True)
json.dump(out, open("../probe.json", "w"), ensure_ascii=False, indent=1)
