"""
ATAS (Binance) — COMPLEMENTO del bloque AVIZOR (no es la base).

La base AVIZOR es Coinalyze (agregado de todos los exchanges): OI, FR, CVD spot,
CVD futuros, liquidaciones + veredicto de divergencia spot↔futuros.

Esto replica el matiz de ATAS: CVD de UN SOLO exchange (Binance), spot vs futuros
de BTCUSDT, para ver si coinciden o divergen SIN ruido entre exchanges.

Fuente GRATIS: velas de Binance (spot api.binance.com, futuros fapi.binance.com).
El campo taker-buy base volume (índice 9 de la vela) da el delta por barra:
    delta_barra = 2 * takerBuyBase - volumen      (compra - venta)
    CVD         = acumulado de los deltas
⚠️ Es un CVD POR BARRA (proxy), no el tick real de ATAS. Para "coincide/diverge"
   en 1H y diario va sobrado; no es idéntico al pixel de ATAS.

22-dic-2026: Binance está bloqueado en el sandbox de pruebas; en GitHub Actions
   sí se alcanza. Si falla, devuelve _pendiente sin romper el informe.
"""
from __future__ import annotations
import os, urllib.request, json

SPOT_URL = "https://api.binance.com/api/v3/klines"
FUT_URL = "https://fapi.binance.com/fapi/v1/klines"

# interval + nº de barras por tipo de informe (ventana de lectura)
_VENTANA = {
    "pulso": ("1h", 48),     # ~2 días de horario
    "4h": ("1h", 48),
    "horario": ("1h", 48),
    "diario": ("1d", 30),    # ~1 mes de diario
    "semanal": ("1d", 90),   # ~1 trimestre
}


def _klines(url: str, symbol: str, interval: str, limit: int):
    """Velas de Binance. Lista de filas crudas o None si falla/bloqueado."""
    try:
        q = f"{url}?symbol={symbol}&interval={interval}&limit={limit}"
        req = urllib.request.Request(q, headers={"User-Agent": "carmon/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def _cvd(filas):
    """(cvd_neto_ventana, pendiente_signo) a partir de velas de Binance.
    Fila Binance: [0]openTime [5]volume [9]takerBuyBase. delta = 2*tbb - vol."""
    if not filas:
        return None, None
    deltas = []
    for f in filas:
        try:
            vol = float(f[5]); tbb = float(f[9])
            deltas.append(2.0 * tbb - vol)
        except Exception:
            continue
    if not deltas:
        return None, None
    neto = sum(deltas)
    # pendiente reciente: signo del delta de la última barra cerrada
    ult = deltas[-1]
    return neto, (1 if ult > 0 else (-1 if ult < 0 else 0))


def _signo(x):
    return 0 if x is None else (1 if x > 0 else (-1 if x < 0 else 0))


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
                f"{'compra' if ss>0 else 'venta'} real en Binance"), "coinciden"
    if ss != sf and ss != 0 and sf != 0:
        quien = ("spot compra pero futuros venden" if ss > 0
                 else "futuros compran pero spot vende")
        manda = "mandan los derivados" if abs(futs) >= abs(spot) else "manda el contado"
        return f"DIVERGENCIA Binance: {quien} → {manda}", "divergen"
    return "sin señal clara en Binance", "neutral"


def fetch(informe: str = "diario") -> dict:
    """CVD Binance spot vs futuros (complemento ATAS del AVIZOR)."""
    interval, limit = _VENTANA.get(informe, ("1d", 30))
    spot_raw = _klines(SPOT_URL, "BTCUSDT", interval, limit)
    fut_raw = _klines(FUT_URL, "BTCUSDT", interval, limit)
    if spot_raw is None and fut_raw is None:
        return {"_pendiente": True, "_motivo": "Binance no alcanzable (¿bloqueado?)",
                "_fuente": "ATAS/Binance"}
    cvd_spot, p_spot = _cvd(spot_raw)
    cvd_futs, p_futs = _cvd(fut_raw)
    texto, estado = _veredicto(cvd_spot, cvd_futs)
    return {
        "cvd_spot_bnc": cvd_spot,
        "cvd_futs_bnc": cvd_futs,
        "pend_spot": p_spot,
        "pend_futs": p_futs,
        "veredicto": texto,
        "estado": estado,            # coinciden / divergen / neutral / parcial / s/d
        "ventana": f"{limit}×{interval}",
        "tf": interval,
        "_fuente": "ATAS/Binance (taker-buy klines, proxy por barra)",
    }
