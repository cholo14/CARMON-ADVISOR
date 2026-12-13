"""Intermercado — correlación rolling BTC vs índices + beta (medidor de riesgo macro)."""
from __future__ import annotations
import numpy as np
import pandas as pd


def _ret(s: pd.Series) -> pd.Series:
    return s.pct_change().dropna()


def _por_dia(s: pd.Series) -> pd.Series:
    """Normaliza el índice a fecha (00:00) y deja un valor por día → alinea fuentes distintas."""
    s = s.copy()
    s.index = pd.to_datetime(s.index).normalize()
    return s[~s.index.duplicated(keep="last")].sort_index()


def correlacion(btc: pd.Series, indice: pd.Series, ventana: int = 20):
    al = pd.concat([_ret(_por_dia(btc)), _ret(_por_dia(indice))], axis=1, join="inner").dropna()
    if len(al) < ventana:
        return None
    al = al.iloc[-ventana:]
    y, x = al.iloc[:, 0].to_numpy(), al.iloc[:, 1].to_numpy()
    if x.std() == 0 or y.std() == 0:
        return None
    return {"correlacion": round(float(np.corrcoef(x, y)[0, 1]), 3),
            "beta": round(float(np.cov(y, x)[0, 1] / np.var(x)), 2), "ventana": ventana, "n": len(al)}


def lectura(c):
    if c is None:
        return "sin dato"
    if c >= 0.6:
        return "alta (riesgo macro)"
    if c >= 0.3:
        return "media"
    if c <= -0.3:
        return "inversa (refugio)"
    return "baja (desacoplado)"


def paquete(btc, sp500=None, nasdaq=None) -> dict:
    out = {}
    for nombre, idx in (("sp500", sp500), ("nasdaq", nasdaq)):
        if idx is None:
            continue
        for v in (7, 20):
            c = correlacion(btc, idx, v)
            if c:
                out[f"{nombre}_{v}d"] = {**c, "lectura": lectura(c["correlacion"])}
    return out
