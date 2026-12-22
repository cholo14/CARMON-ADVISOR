"""
Fetcher del AVIZOR — funding/OI/CVD/liquidaciones desde COINALYZE (fuente oficial).
API v1 (base https://api.coinalyze.net/v1), auth cabecera api_key.

9-nov-2026: CVD separado SPOT vs FUTUROS → veredicto de DIVERGENCIA (quién empuja).
TF parametrizable por informe (semanal→1day, diario→4hour, 4h→1hour).
⚠️ Los símbolos spot/coin/stable de Coinalyze se verifican en el 1er run real;
todo degrada a "s/d" sin romper el job.
"""
from __future__ import annotations
import os
import time
import requests

BASE = "https://api.coinalyze.net/v1"
SYMBOL = "BTCUSDT_PERP.A"                 # perp stablecoin agregado (futuros)
SYM_SPOT = "BTCUSDT.A"                    # spot agregado (⚠️ verificar en vivo)
F_NEUTRAL = 0.0001
F_LIGERO = 0.0003
# TF del avizor según el informe (un escalón por debajo de la ficha)
TF_POR_INFORME = {"semanal": "1day", "diario": "4hour", "pulso_4h": "1hour"}
VENTANA = {"1hour": 24 * 3600, "4hour": 4 * 24 * 3600, "1day": 14 * 24 * 3600}


def _get(path: str, params: dict):
    key = os.getenv("COINALYZE_API_KEY")
    if not key:
        raise RuntimeError("falta COINALYZE_API_KEY")
    r = requests.get(f"{BASE}{path}", params=params, headers={"api_key": key}, timeout=20)
    r.raise_for_status()
    return r.json()


def _safe(path: str, params: dict, default=None):
    """_get que NO rompe: si una llamada falla (rate-limit 429, etc.) devuelve default."""
    try:
        return _get(path, params)
    except Exception:  # noqa: BLE001
        return default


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


_SPOT_SYM = None  # cache del símbolo spot descubierto


def _descubrir_spot():
    """Descubre el símbolo spot de BTC en Coinalyze (prefiere Binance). '' si no hay."""
    global _SPOT_SYM
    if _SPOT_SYM is not None:
        return _SPOT_SYM
    try:
        mkts = _get("/spot-markets", {})
        cands = [m for m in (mkts or [])
                 if m.get("base_asset") == "BTC" and m.get("quote_asset") in ("USDT", "USD")
                 and m.get("has_buy_sell_data")]
        cands.sort(key=lambda m: 0 if "binance" in str(m.get("exchange", "")).lower() else 1)
        _SPOT_SYM = cands[0]["symbol"] if cands else ""
    except Exception:  # noqa: BLE001
        _SPOT_SYM = ""
    return _SPOT_SYM


def _cvd(symbol: str, interval: str, desde: int, ahora: int):
    """CVD acumulado (delta compra-venta) de un símbolo en la ventana. None si falla."""
    try:
        oh = _ult_history(_get("/ohlcv-history", {"symbols": symbol, "interval": interval, "from": desde, "to": ahora}))
        if not oh:
            return None, None
        cvd = sum(2 * float(c.get("bv", 0)) - float(c.get("v", 0)) for c in oh)
        precio_chg = (float(oh[-1]["c"]) / float(oh[0]["c"]) - 1) if "c" in oh[0] else None
        return cvd, precio_chg
    except Exception:  # noqa: BLE001
        return None, None


def _signo(x):
    return 0 if not isinstance(x, (int, float)) or abs(x) < 1e-9 else (1 if x > 0 else -1)


def _divergencia(cvd_spot, cvd_futs, precio_chg):
    """Veredicto de la situación actual: quién empuja + si hay divergencia spot↔futuros."""
    sf = _signo(cvd_futs)
    ss = _signo(cvd_spot)
    if cvd_futs is None and cvd_spot is None:
        return "s/d"
    if cvd_spot is None:  # solo futuros
        d = "compra" if sf > 0 else "venta" if sf < 0 else "plano"
        return f"solo futuros (s/d spot): presión de {d} en perpetuos"
    if ss == sf and ss != 0:
        d = "compradora" if ss > 0 else "vendedora"
        return f"spot y futuros ALINEADOS ({d}) → movimiento real, sin divergencia"
    # direcciones distintas = divergencia
    quien = "spot compra pero futuros venden" if ss > 0 else "futuros compran pero spot vende"
    manda = "los derivados mandan" if abs(cvd_futs or 0) >= abs(cvd_spot or 0) else "el contado manda"
    ctx = ""
    if isinstance(precio_chg, (int, float)):
        ctx = f" (precio {precio_chg*100:+.1f}%)"
    return f"DIVERGENCIA{ctx}: {quien} → {manda}"


def _lsr(symbol: str, interval: str, desde: int, ahora: int):
    """Ratio long/short de CUENTAS (Coinalyze). Capa Molina (contrarian).
    Devuelve (ratio_actual, tendencia). None si falla."""
    h = _ult_history(_safe("/long-short-ratio-history",
                           {"symbols": symbol, "interval": interval, "from": desde, "to": ahora}, []))
    if not h:
        return None, None
    def _r(item):
        if "r" in item:
            return float(item["r"])
        l, s = item.get("l"), item.get("s")
        return (float(l) / float(s)) if (l and s and float(s) != 0) else None
    actual = _r(h[-1]); prev = _r(h[0])
    tend = None
    if isinstance(actual, (int, float)) and isinstance(prev, (int, float)):
        tend = "subiendo" if actual > prev else "bajando" if actual < prev else "plano"
    return actual, tend


def _lsr_lectura(r):
    """Clasificación contrarian del ratio L/S de cuentas."""
    if not isinstance(r, (int, float)):
        return "s/d", "neutral"
    if r >= 3.0:
        return "récord largo", "bajista"      # masa muy larga → debilidad (contrarian)
    if r >= 2.0:
        return "largos altos", "bajista"
    if r <= 1.2:
        return "cortos/neutral", "alcista"     # poca gente larga → base para rebote
    return "equilibrado", "neutral"


def fetch(symbol: str = SYMBOL, informe: str = "diario", interval: str | None = None) -> dict:
    if not os.getenv("COINALYZE_API_KEY"):
        return {"_pendiente": True, "_motivo": "falta COINALYZE_API_KEY"}
    interval = interval or TF_POR_INFORME.get(informe, "1hour")
    ahora = int(time.time()); desde = ahora - VENTANA.get(interval, 24 * 3600)

    # cada llamada va blindada (_safe): un fallo puntual (rate-limit) no tumba el bloque entero.
    funding = _valor_actual(_safe("/funding-rate", {"symbols": symbol}))
    # Coinalyze devuelve el funding ya en % (p.ej. 0.01 = 0.01%/8h) → pasamos a fracción.
    if isinstance(funding, (int, float)):
        funding = funding / 100.0
    oi_now = _valor_actual(_safe("/open-interest", {"symbols": symbol, "convert_to_usd": "true"}))
    oi_hist = _ult_history(_safe("/open-interest-history", {"symbols": symbol, "interval": interval, "from": desde, "to": ahora, "convert_to_usd": "true"}, []))
    oi_prev = float(oi_hist[0]["c"]) if oi_hist and "c" in oi_hist[0] else None
    oi_chg = (oi_now / oi_prev - 1) if (oi_now and oi_prev) else None

    cvd_futs, precio_chg = _cvd(symbol, interval, desde, ahora)
    spot_sym = _descubrir_spot()
    cvd_spot, _ = _cvd(spot_sym, interval, desde, ahora) if spot_sym else (None, None)
    cvd = cvd_futs if cvd_futs is not None else None  # compat
    divergencia = _divergencia(cvd_spot, cvd_futs, precio_chg)

    liq = _ult_history(_safe("/liquidation-history", {"symbols": symbol, "interval": interval, "from": desde, "to": ahora, "convert_to_usd": "true"}, []))
    liq_long = sum(float(x.get("l", 0)) for x in liq) if liq else None
    liq_short = sum(float(x.get("s", 0)) for x in liq) if liq else None

    votos = 0
    if funding is not None:
        # Funding es señal CONTRARIA: positivo (longs saturados) → sesgo bajista.
        votos += -1 if funding > F_NEUTRAL else (1 if funding < -F_NEUTRAL else 0)
    if oi_chg is not None:
        votos += 1 if oi_chg > 0.01 else (-1 if oi_chg < -0.01 else 0)
    if cvd_futs is not None:
        votos += 1 if cvd_futs > 0 else (-1 if cvd_futs < 0 else 0)
    sesgo = "alcista" if votos >= 2 else ("bajista" if votos <= -2 else "neutral")
    fet, fsigno = _lectura_funding(funding) if funding is not None else ("—", "—")

    # ── Capa Molina: ratio L/S de cuentas (contrarian) — NO altera el sesgo avizor ──
    lsr, lsr_tend = _lsr(symbol, interval, desde, ahora)
    lsr_lect, lsr_sesgo = _lsr_lectura(lsr)

    return {"funding": funding, "funding_lectura": fet, "funding_signo": fsigno,
            "oi_usd": oi_now, "oi_chg_24h": oi_chg,
            "cvd_24h": cvd, "cvd_spot": cvd_spot, "cvd_futs": cvd_futs,
            "cvd_divergencia": divergencia, "precio_chg": precio_chg,
            "liq_long_24h": liq_long, "liq_short_24h": liq_short,
            "lsr": lsr, "lsr_tend": lsr_tend, "lsr_lectura": lsr_lect, "lsr_sesgo": lsr_sesgo,
            "sesgo": sesgo, "tf": interval, "_fuente": "Coinalyze"}
