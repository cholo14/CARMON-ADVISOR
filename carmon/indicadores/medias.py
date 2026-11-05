"""Medias y momentum (Wilder) sobre cierres diarios/4H."""
from __future__ import annotations
import numpy as np
import pandas as pd


def sma(c: pd.Series, n: int) -> float | None:
    return float(c.iloc[-n:].mean()) if len(c) >= n else None


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rma(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1 / n, adjust=False).mean()


def rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    g = rma(d.clip(lower=0), n)
    p = rma(-d.clip(upper=0), n)
    rs = g / p.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def macd(c: pd.Series, r: int = 12, l: int = 26, s: int = 9):
    linea = ema(c, r) - ema(c, l)
    sig = ema(linea, s)
    return linea, sig, linea - sig
