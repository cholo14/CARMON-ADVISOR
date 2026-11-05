"""Fetcher de LIQUIDEZ — muros del libro (Binance depth). Clusters de liquidación = hueco conocido."""
from __future__ import annotations
import statistics
import requests

BINANCE_DEPTH = "https://api.binance.com/api/v3/depth"
_UA = {"User-Agent": "Mozilla/5.0 (CARMON Advisor)"}


def _depth(symbol="BTCUSDT", limit=5000):
    r = requests.get(BINANCE_DEPTH, params={"symbol": symbol, "limit": limit}, headers=_UA, timeout=20)
    r.raise_for_status()
    return r.json()


def _muros(niveles, factor, tope=5):
    tamanos = [float(q) for _, q in niveles]
    if len(tamanos) < 3:
        return []
    ref = statistics.median(tamanos)
    if ref == 0:
        return []
    muros = [{"precio": float(p), "btc": float(q), "x_mediana": round(float(q) / ref, 1)}
             for p, q in niveles if float(q) >= factor * ref]
    return sorted(muros, key=lambda m: m["btc"], reverse=True)[:tope]


def fetch(symbol="BTCUSDT", factor_muro=8.0) -> dict:
    d = _depth(symbol)
    bids, asks = d.get("bids", []), d.get("asks", [])
    mid = (float(bids[0][0]) + float(asks[0][0])) / 2 if bids and asks else None
    return {"precio_mid": mid, "muros_compra": _muros(bids, factor_muro),
            "muros_venta": _muros(asks, factor_muro),
            "_nota": "clusters de liquidación = hueco conocido; solo muros de libro"}
