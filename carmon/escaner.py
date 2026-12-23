"""
Escáner Koncorde multi-activo (CARMON).

Recorre una watchlist y calcula el Koncorde (misma lógica que el informe, ya
invertida: la VERDE cruza por encima de la media + gatillo AO) para cada activo,
y arma un mensaje de Telegram con los que están en señal.

Por defecto escanea en diario (1D). Solo BTC/ETH… lo que haya en config
`escaner.watchlist`. Un activo sin datos en la fuente gratis se marca s/d y no
rompe el escaneo. Fuentes gratis (OHLCV de binance.vision, igual que el resto).
"""
from __future__ import annotations

from . import load_config
from .fetchers import precio
from .indicadores import koncorde, bitman
from .cache import obtener

# Estados que merecen aviso, con su etiqueta
_AVISO = {
    "compra":         "🟢 COMPRA (gatillo)",
    "cruce_aviso":    "🟠 preparación (verde sobre media, falta AO)",
    "venta":          "🔴 SALIDA",
    "salida_aviso":   "🟠 salida en formación",
    "bajista_fuerte": "🔴 bajista fuerte",
}
_ORDEN = ["compra", "cruce_aviso", "venta", "salida_aviso", "bajista_fuerte"]


def _watchlist() -> list[str]:
    cfg = load_config()
    wl = (cfg.get("escaner") or {}).get("watchlist")
    return wl or [cfg["activo_principal"]]


def escanear(symbols: list[str] | None = None, interval: str = "1d") -> list[dict]:
    """Devuelve [{symbol, ...paquete koncorde}] para cada activo de la watchlist."""
    symbols = symbols or _watchlist()
    out = []
    for sym in symbols:
        try:
            velas = obtener(f"precio_{sym}_{interval}", "rapido",
                            lambda s=sym: precio.fetch(symbol=s, interval=interval))
            p = koncorde.paquete(precio.a_dataframe(velas))
            if p.get("_error"):
                out.append({"symbol": sym, "estado": "s/d", "_error": p["_error"]})
            else:
                out.append({"symbol": sym, **p})
        except Exception as e:  # noqa: BLE001 — un activo sin datos no tumba el escaneo
            out.append({"symbol": sym, "estado": "s/d", "_error": str(e)[:80]})
    return out


def _nombre(sym: str) -> str:
    return sym.replace("USDT", "").replace("USD", "")


def _mago_veredicto(p: dict) -> str:
    """Veredicto MAGO (LONG/SHORT/ESPERAR) desde el paquete Bitman de un activo."""
    if not p or p.get("_error"):
        return "s/d"
    v = 0
    v += 1 if p.get("ao_sobre0") else -1
    v += 1 if p.get("sqz_color") == "verde" else -1
    v += 1 if p.get("precio_vs_ema50") == "sobre" else -1
    ml = (p.get("ml_rsi") or {}).get("estado", "")
    if "alc" in ml:
        v += 1
    elif "baj" in ml:
        v -= 1
    return "LONG" if v >= 2 else "SHORT" if v <= -2 else "ESPERAR"


def escanear_completo(symbols: list[str] | None = None) -> list[dict]:
    """Por activo: Koncorde + MAGO en Diario (d) y Semanal (s). Para el dashboard."""
    symbols = symbols or _watchlist()
    out = []
    for sym in symbols:
        fila = {"symbol": sym, "nombre": _nombre(sym)}
        for tf_lbl, interval in (("d", "1d"), ("s", "1w")):
            try:
                df = precio.a_dataframe(obtener(
                    f"precio_{sym}_{interval}", "rapido",
                    lambda s=sym, i=interval: precio.fetch(symbol=s, interval=i)))
                k = koncorde.paquete(df)
                m = bitman.paquete(df)
                fila[tf_lbl] = {
                    "koncorde": "s/d" if k.get("_error") else k.get("estado", "s/d"),
                    "mago": _mago_veredicto(m),
                }
            except Exception as e:  # noqa: BLE001
                fila[tf_lbl] = {"koncorde": "s/d", "mago": "s/d", "_error": str(e)[:60]}
        out.append(fila)
    return out


def mensaje_tg(resultados: list[dict], interval: str = "1d") -> str:
    """Mensaje de Telegram: una línea por activo en señal (ordenado por tipo)."""
    tf = {"1d": "1D", "1w": "1S", "4h": "4H"}.get(interval, interval.upper())
    filas = []
    for est in _ORDEN:
        for r in resultados:
            if r.get("estado") != est:
                continue
            extra = ""
            if est in ("compra", "cruce_aviso") and isinstance(r.get("ao"), (int, float)):
                extra = f" · AO {r['ao']:+.0f} ({r.get('ao_barras_verdes', 0)}🟩)"
            form = " ⏳" if r.get("en_formacion") else ""
            filas.append(f"{_nombre(r['symbol'])}: {_AVISO[est]}{extra}{form}")
    cab = f"🔍 **CARMON · Escáner Koncorde ({tf})**"
    if not filas:
        return f"{cab}\nSin señales en la watchlist ahora mismo."
    return cab + "\n" + "\n".join(filas)
