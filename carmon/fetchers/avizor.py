"""
Fetcher del AVIZOR — funding/OI/CVD/liquidaciones desde COINALYZE (fuente oficial, NO cambiar).
API v1 (base https://api.coinalyze.net/v1), auth cabecera api_key. Símbolo agregado BTCUSDT_PERP.A.
⚠️ Verificar forma de respuesta y símbolo en el primer run real.
"""
from __future__ import annotations
import os
import time
import requests

BASE = "https://api.coinalyze.net/v1"
SYMBOL = "BTCUSDT_PERP.A"
F_NEUTRAL = 0.0001
F_LIGERO = 0.0003


def _get(path: str, params: dict):
    key = os.getenv("COINALYZE_API_KEY")
    if not key:
        raise RuntimeError("falta COINALYZE_API_KEY")
    r = requests.get(f"{BASE}{path}", params=params, headers={"api_key": key}, timeout=20)
    r.raise_for_status()
    return r.json()


def _ult_history(resp) -> list[dict]:
    if isinstance(resp, list) and resp and isinstance(resp[0], dict):
        return resp[0].get("history", resp[0].get("data", []))
    if isinstance(resp, dict):
        return resp.get("history", resp.get("data", []))
    return []


def _valor_actual(resp):
    if isinstance(resp, list) and resp:
        it = resp[0]
        return float(it.get("value")) if "value" in it else None
    return None


def _lectura_funding(f: float):
    a = abs(f)
    et = "neutral" if a < F_NEUTRAL else ("ligero" if a < F_LIGERO else "cargado")
    return et, ("largos pagan" if f > 0 else "cortos pagan")


def fetch(symbol: str = SYMBOL) -> dict:
    if not os.getenv("COINALYZE_API_KEY"):
        return {"_pendiente": True, "_motivo": "falta COINALYZE_API_KEY"}
    ahora = int(time.time()); desde = ahora - 24 * 3600
    funding = _valor_actual(_get("/funding-rate", {"symbols": symbol}))
    oi_now = _valor_actual(_get("/open-interest", {"symbols": symbol, "convert_to_usd": "true"}))
    oi_hist = _ult_history(_get("/open-interest-history", {"symbols": symbol, "interval": "1hour", "from": desde, "to": ahora, "convert_to_usd": "true"}))
    oi_prev = float(oi_hist[0]["c"]) if oi_hist and "c" in oi_hist[0] else None
    oi_chg = (oi_now / oi_prev - 1) if (oi_now and oi_prev) else None
    ohlcv = _ult_history(_get("/ohlcv-history", {"symbols": symbol, "interval": "1hour", "from": desde, "to": ahora}))
    cvd = None
    if ohlcv:
        try:
            cvd = sum(2 * float(c.get("bv", 0)) - float(c.get("v", 0)) for c in ohlcv)
        except (TypeError, ValueError):
            cvd = None
    liq = _ult_history(_get("/liquidation-history", {"symbols": symbol, "interval": "1hour", "from": desde, "to": ahora, "convert_to_usd": "true"}))
    liq_long = sum(float(x.get("l", 0)) for x in liq) if liq else None
    liq_short = sum(float(x.get("s", 0)) for x in liq) if liq else None
    votos = 0
    if funding is not None:
        votos += 1 if funding > F_NEUTRAL else (-1 if funding < -F_NEUTRAL else 0)
    if oi_chg is not None:
        votos += 1 if oi_chg > 0.01 else (-1 if oi_chg < -0.01 else 0)
    if cvd is not None:
        votos += 1 if cvd > 0 else (-1 if cvd < 0 else 0)
    sesgo = "alcista" if votos >= 2 else ("bajista" if votos <= -2 else "neutral")
    fet, fsigno = _lectura_funding(funding) if funding is not None else ("—", "—")
    return {"funding": funding, "funding_lectura": fet, "funding_signo": fsigno,
            "oi_usd": oi_now, "oi_chg_24h": oi_chg, "cvd_24h": cvd,
            "liq_long_24h": liq_long, "liq_short_24h": liq_short, "sesgo": sesgo, "_fuente": "Coinalyze"}
