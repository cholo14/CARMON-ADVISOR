"""
Opciones BTC — Deribit (API pública, gratis, sin clave). Capa Molina.

Del vencimiento más cercano: max pain (imán al vencimiento), ratio put/call por OI,
y muros de calls/puts (strikes con más interés abierto). Degrada a {"_error": ...}.
"""
from __future__ import annotations
import re
import datetime as dt
from collections import defaultdict
import requests

BASE = "https://www.deribit.com/api/v2/public"
_RE = re.compile(r"BTC-(\d{1,2}[A-Z]{3}\d{2})-(\d+(?:\.\d+)?)-([CP])$")


def _book():
    r = requests.get(f"{BASE}/get_book_summary_by_currency",
                     params={"currency": "BTC", "kind": "option"}, timeout=20)
    r.raise_for_status()
    return r.json().get("result", [])


def _fecha(exp: str):
    try:
        return dt.datetime.strptime(exp, "%d%b%y")
    except ValueError:
        return dt.datetime.max


def fetch(precio_actual: float | None = None) -> dict:
    data = _book()
    if not data:
        return {"_error": "deribit sin datos"}
    exps = defaultdict(list)
    for it in data:
        m = _RE.match(it.get("instrument_name", "") or "")
        if not m:
            continue
        exp, strike, cp = m.group(1), float(m.group(2)), m.group(3)
        oi = float(it.get("open_interest") or 0)
        exps[exp].append((strike, cp, oi))
    if not exps:
        return {"_error": "deribit sin opciones"}

    hoy = dt.datetime.utcnow()
    futuros = sorted([e for e in exps if _fecha(e) >= hoy], key=_fecha)
    exp = futuros[0] if futuros else sorted(exps, key=_fecha)[-1]
    legs = exps[exp]
    strikes = sorted({s for s, _, _ in legs})
    call_oi, put_oi = defaultdict(float), defaultdict(float)
    for s, cp, oi in legs:
        (call_oi if cp == "C" else put_oi)[s] += oi

    def dolor(K):   # pago total a tenedores si expira en K (max pain = mínimo)
        return sum(call_oi[s] * max(0.0, K - s) + put_oi[s] * max(0.0, s - K) for s in strikes)

    max_pain = min(strikes, key=dolor) if strikes else None
    tot_c, tot_p = sum(call_oi.values()), sum(put_oi.values())
    pc = round(tot_p / tot_c, 2) if tot_c else None
    call_wall = max(call_oi, key=call_oi.get) if call_oi else None
    put_wall = max(put_oi, key=put_oi.get) if put_oi else None
    sesgo = "neutral"
    if precio_actual and max_pain:
        if precio_actual < max_pain * 0.98:
            sesgo = "alcista"       # imán por encima → tira al alza hacia el vencimiento
        elif precio_actual > max_pain * 1.02:
            sesgo = "bajista"
    return {"expiry": exp, "max_pain": max_pain, "pc_ratio": pc,
            "call_wall": call_wall, "put_wall": put_wall, "sesgo": sesgo, "_fuente": "Deribit"}
