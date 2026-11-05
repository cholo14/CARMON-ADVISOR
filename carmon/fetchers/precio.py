"""Fetcher de precio / OHLCV — data-api.binance.vision (gratis, sin clave)."""
from __future__ import annotations
import requests
import pandas as pd

from .. import load_config


def fetch(symbol: str | None = None, interval: str = "1d", limit: int = 1000) -> list[dict]:
    cfg = load_config()
    symbol = symbol or cfg["activo_principal"]
    url = cfg["endpoints"]["binance_klines"]
    r = requests.get(url, params={"symbol": symbol, "interval": interval, "limit": limit}, timeout=20)
    r.raise_for_status()
    return [{"t": int(x[0]), "open": float(x[1]), "high": float(x[2]),
             "low": float(x[3]), "close": float(x[4]), "volume": float(x[5])} for x in r.json()]


def a_dataframe(velas: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(velas)
    df["fecha"] = pd.to_datetime(df["t"], unit="ms")
    return df.set_index("fecha")


def cierres(velas: list[dict]) -> pd.Series:
    return a_dataframe(velas)["close"]
