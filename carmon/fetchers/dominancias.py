"""Fetcher de DOMINANCIAS — CoinGecko /global (gratis). BTC.D/USDT.D/TOTAL3/ETH-BTC + cuadrante."""
from __future__ import annotations
import requests

from .. import load_config
from ..cache import leer, escribir

_HIST = "dominancias_hist"


def _global() -> dict:
    url = load_config()["endpoints"]["coingecko"] + "/global"
    r = requests.get(url, timeout=20); r.raise_for_status()
    return r.json()["data"]


def _eth_btc():
    url = load_config()["endpoints"]["coingecko"] + "/simple/price"
    r = requests.get(url, params={"ids": "ethereum,bitcoin", "vs_currencies": "usd"}, timeout=20)
    r.raise_for_status(); j = r.json()
    try:
        return j["ethereum"]["usd"] / j["bitcoin"]["usd"]
    except (KeyError, ZeroDivisionError):
        return None


def _cuadrante(btc_d, usdt_d, btc_d_prev, usdt_d_prev):
    if btc_d_prev is None or usdt_d_prev is None:
        return "sin histórico"
    if usdt_d - usdt_d_prev > 0:
        return "RISK-OFF (dinero a stables)"
    if btc_d - btc_d_prev > 0:
        return "BTC SEASON (dinero a BTC)"
    return "ALT SEASON (dinero a alts)"


def fetch() -> dict:
    g = _global(); mcp = g["market_cap_percentage"]
    btc_d, usdt_d, eth_d = mcp.get("btc"), mcp.get("usdt"), mcp.get("eth")
    total = g["total_market_cap"]["usd"]
    total3 = total * (1 - (btc_d + eth_d) / 100) if None not in (btc_d, eth_d) else None
    prev = (leer(_HIST) or {}).get("data", {})
    cuad = _cuadrante(btc_d, usdt_d, prev.get("btc_d"), prev.get("usdt_d"))
    escribir(_HIST, {"btc_d": btc_d, "usdt_d": usdt_d})
    return {"btc_d": btc_d, "usdt_d": usdt_d, "eth_d": eth_d, "total3_usd": total3,
            "eth_btc": _eth_btc(), "cuadrante": cuad}
