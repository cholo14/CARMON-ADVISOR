"""
Indicadores Bitman/MAGO — réplica en Python de los Pine del lienzo de Carlos.

Fiel a las fuentes:
  - AO (Awesome Oscillator): SMA(hl2,5) − SMA(hl2,34), color por diff.
  - ADX (Wilder): adxlen=14, dilen=14.
  - SQZ momentum (LazyBear, de "SQZ+ADX+TTM [Rolgui]"): linreg(close − base, 20).
  - BBWP (The_Caretaker): percentil del Bollinger Band Width (basis SMA 7, lookback 100).
  - ML RSI [BackQuant]: RSI(14) suavizado EMA(4) + k-means 3 clusters → umbrales dinámicos.

Cada paquete(df) devuelve los valores ACTUALES de un TF + su lectura. Todo del precio
(cero capturas). Fidelidad a validar contra TradingView, como se hizo con el Koncorde.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ───────── helpers ─────────
def _ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def _rma(s, n):
    return s.ewm(alpha=1.0 / n, adjust=False).mean()


def _true_range(df):
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    return pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)


def _linreg_endpoint(series: pd.Series, n: int) -> pd.Series:
    """Valor de la recta de regresión en el punto actual (= Pine linreg(src,n,0))."""
    x = np.arange(n, dtype=float)
    sx = x.sum(); sxx = (x * x).sum()
    denom = n * sxx - sx * sx
    def f(w):
        sy = w.sum(); sxy = (x * w).sum()
        b = (n * sxy - sx * sy) / denom
        a = (sy - b * sx) / n
        return a + b * (n - 1)
    return series.rolling(n).apply(f, raw=True)


# ───────── AO ─────────
def ao(df, rapida=5, lenta=34):
    hl2 = (df["high"] + df["low"]) / 2.0
    return hl2.rolling(rapida).mean() - hl2.rolling(lenta).mean()


# ───────── ADX (Wilder) ─────────
def adx(df, dilen=14, adxlen=14):
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr = _rma(_true_range(df), dilen)
    plus = 100 * _rma(pd.Series(plus_dm, index=df.index), dilen) / tr
    minus = 100 * _rma(pd.Series(minus_dm, index=df.index), dilen) / tr
    s = (plus + minus).replace(0.0, np.nan)
    return 100 * _rma((plus - minus).abs() / s, adxlen)


# ───────── SQZ momentum (LazyBear) ─────────
def sqz_momentum(df, length=20):
    c = df["close"]
    hh = df["high"].rolling(length).max()
    ll = df["low"].rolling(length).min()
    base = ((hh + ll) / 2.0 + c.rolling(length).mean()) / 2.0
    return _linreg_endpoint(c - base, length)


def squeeze_estado(df, bb_len=20, bb_mult=2.0, kc_len=20, kc_mult=1.5):
    c = df["close"]
    basis = c.rolling(bb_len).mean(); dev = bb_mult * c.rolling(bb_len).std(ddof=0)
    up_bb, lo_bb = basis + dev, basis - dev
    kc_basis = c.rolling(kc_len).mean()
    rng = _true_range(df).rolling(bb_len).mean()
    up_kc, lo_kc = kc_basis + rng * kc_mult, kc_basis - rng * kc_mult
    on = (lo_bb > lo_kc) & (up_bb < up_kc)
    off = (lo_bb < lo_kc) & (up_bb > up_kc)
    return on, off


# ───────── BBWP (The_Caretaker) ─────────
def bbwp(df, basis_len=7, lookback=100):
    c = df["close"]
    basis = c.rolling(basis_len).mean()
    bbw = 2 * c.rolling(basis_len).std(ddof=0) / basis
    def pr(w):                       # percentil sobre los ANTERIORES (como The_Caretaker)
        prev = w[:-1]
        return (prev <= w[-1]).sum() * 100.0 / len(prev) if len(prev) else np.nan
    return bbw.rolling(lookback + 1, min_periods=11).apply(pr, raw=True)


# ───────── ML RSI [BackQuant] ─────────
def _rsi(src, n=14):
    d = src.diff()
    up = _rma(d.clip(lower=0), n)
    dn = _rma((-d).clip(lower=0), n)
    rs = up / dn.replace(0.0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100.0)


def ml_rsi(df, rsi_len=14, smooth=True, smooth_p=4, max_iter=50, max_data=3000):
    """RSI(14) suavizado + k-means 3 clusters → umbral largo/corto dinámico."""
    rsi = _rsi(df["close"], rsi_len)
    if smooth:
        rsi = _ema(rsi, smooth_p)
    vals = rsi.dropna().to_numpy()[-max_data:]
    if len(vals) < 10:
        return {"rsi": float(rsi.iloc[-1]) if len(rsi) else None, "estado": "s/d"}
    # init centroides en percentiles 25/50/75
    cent = np.percentile(vals, [25, 50, 75]).astype(float)
    for _ in range(max_iter):
        idx = np.argmin(np.abs(vals[:, None] - cent[None, :]), axis=1)
        nuevo = np.array([vals[idx == k].mean() if np.any(idx == k) else cent[k] for k in range(3)])
        if np.allclose(nuevo, cent):
            break
        cent = np.sort(nuevo)
    short_s, _, long_s = cent
    r = float(rsi.iloc[-1])
    estado = "alcista (fuerza)" if r > long_s else "bajista (débil)" if r < short_s else "neutral"
    return {"rsi": round(r, 1), "long_s": round(float(long_s), 1),
            "short_s": round(float(short_s), 1), "estado": estado}


# ───────── paquete por TF ─────────
def paquete(df: pd.DataFrame) -> dict:
    if df is None or len(df) < 40:
        return {"_error": "sin datos suficientes"}
    c = df["close"]
    a = ao(df); a_prev = a.iloc[-2]
    ad = adx(df)
    sq = sqz_momentum(df); sq_prev = sq.iloc[-2]
    bw = bbwp(df)
    on, off = squeeze_estado(df)
    e50 = _ema(c, 50)
    precio = float(c.iloc[-1])
    ao_now = float(a.iloc[-1]); sq_now = float(sq.iloc[-1])
    return {
        "precio": precio,
        "ao": round(ao_now, 1),
        "ao_color": "verde" if (ao_now - a_prev) > 0 else "rojo",
        "ao_sobre0": ao_now > 0,
        "adx": round(float(ad.iloc[-1]), 1),
        "sqz": round(sq_now, 1),
        "sqz_color": ("verde" if sq_now > 0 else "rojo"),
        "sqz_tendencia": ("creciendo" if sq_now > sq_prev else "menguando"),
        "squeeze": ("ON" if bool(on.iloc[-1]) else "OFF" if bool(off.iloc[-1]) else "—"),
        "bbwp": round(float(bw.iloc[-1]), 0) if pd.notna(bw.iloc[-1]) else None,
        "ema50": round(float(e50.iloc[-1]), 0),
        "precio_vs_ema50": "sobre" if precio >= float(e50.iloc[-1]) else "debajo",
        "ml_rsi": ml_rsi(df),
    }
