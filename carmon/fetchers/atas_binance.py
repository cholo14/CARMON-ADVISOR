"""
ATAS (Binance) vía COINALYZE — complemento del AVIZOR (no es la base).

CVD spot vs futuros de BTC en BINANCE (un solo exchange), para ver si coinciden
o divergen sin ruido entre exchanges. AVIZOR (agregado, todos los exchanges)
MANDA; ATAS solo confirma intradía y NO vota el sesgo.

Por qué Coinalyze y no Binance directo: los runners de GitHub Actions están en
EEUU y api.binance.com / fapi.binance.com bloquean IPs de EEUU (HTTP 451). El
precio/MTF usa binance.vision (no geobloquea), pero para el desglose buy/sell
del CVD usamos Coinalyze —que ya empleamos en el avizor— con sus símbolos
por-exchange de Binance y el campo `bv` (buy volume): delta = 2·bv − v.

Reutiliza el motor probado del avizor (_get, _cvd, _descubrir_spot) para no
duplicar lógica ni fuentes.
"""
from __future__ import annotations
import os
import time

from . import avizor

_PERP_SYM = None  # cache del símbolo perp Binance descubierto


def _descubrir_perp_binance():
    """Símbolo perp BTC/USDT de BINANCE en Coinalyze. '' si no hay."""
    global _PERP_SYM
    if _PERP_SYM is not None:
        return _PERP_SYM
    try:
        mkts = avizor._get("/future-markets", {})
        cands = [m for m in (mkts or [])
                 if m.get("base_asset") == "BTC" and m.get("quote_asset") in ("USDT", "USD")
                 and m.get("is_perpetual") and m.get("has_buy_sell_data")
                 and "binance" in str(m.get("exchange", "")).lower()]
        _PERP_SYM = cands[0]["symbol"] if cands else ""
    except Exception:  # noqa: BLE001
        _PERP_SYM = ""
    return _PERP_SYM


def _signo(x):
    return 0 if not isinstance(x, (int, float)) else (1 if x > 0 else (-1 if x < 0 else 0))


def _veredicto(spot, futs):
    """Mismo criterio que avizor._divergencia pero etiquetado Binance (ATAS)."""
    if spot is None and futs is None:
        return "s/d", "s/d"
    if spot is None:
        d = "compra" if futs > 0 else "venta"
        return f"solo futuros Binance ({d}); spot s/d", "parcial"
    if futs is None:
        d = "compra" if spot > 0 else "venta"
        return f"solo spot Binance ({d}); futuros s/d", "parcial"
    ss, sf = _signo(spot), _signo(futs)
    if ss == sf and ss != 0:
        d = "al alza" if ss > 0 else "a la baja"
        return (f"spot y futuros Binance COINCIDEN {d} → "
                f"{'compra' if ss > 0 else 'venta'} real en Binance"), "coinciden"
    if ss != sf and ss != 0 and sf != 0:
        quien = ("spot compra pero futuros venden" if ss > 0
                 else "futuros compran pero spot vende")
        manda = "mandan los derivados" if abs(futs) >= abs(spot) else "manda el contado"
        return f"DIVERGENCIA Binance: {quien} → {manda}", "divergen"
    return "sin señal clara en Binance", "neutral"


def fetch(informe: str = "diario") -> dict:
    if not os.getenv("COINALYZE_API_KEY"):
        return {"_pendiente": True, "_motivo": "falta COINALYZE_API_KEY", "_fuente": "ATAS/Binance"}
    interval = avizor.TF_POR_INFORME.get(informe, "1hour")
    ahora = int(time.time())
    desde = ahora - avizor.VENTANA.get(interval, 24 * 3600)

    spot_sym = avizor._descubrir_spot()          # ya prefiere Binance
    perp_sym = _descubrir_perp_binance()
    cvd_spot, _ = avizor._cvd(spot_sym, interval, desde, ahora) if spot_sym else (None, None)
    cvd_futs, _ = avizor._cvd(perp_sym, interval, desde, ahora) if perp_sym else (None, None)

    if cvd_spot is None and cvd_futs is None:
        return {"_pendiente": True, "_motivo": "Binance s/d en Coinalyze", "_fuente": "ATAS/Binance"}
    texto, estado = _veredicto(cvd_spot, cvd_futs)
    return {
        "cvd_spot_bnc": cvd_spot,
        "cvd_futs_bnc": cvd_futs,
        "veredicto": texto,
        "estado": estado,            # coinciden / divergen / neutral / parcial / s/d
        "tf": interval,
        "_fuente": "ATAS/Binance (Coinalyze, buy/sell vol)",
    }
