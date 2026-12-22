"""
Tablas Técnico / MAGO / Bitman multi-temporal — calculadas SIN capturas.

Para cada temporalidad calcula el paquete Bitman (AO, ADX, SQZ, BBWP, EMA50,
ML RSI) + Koncorde (montaña/media/estado), replicando lo que Carlos leía a mano
en TradingView.

Fuente GRATIS: velas de Binance (binance.vision) vía precio.fetch.
  4H · 1D · 1S(1w) · 1M → nativas de Binance
  2S(2 semanas) → por resampleo de velas diarias (Binance no tiene intervalo 2w)

⚠️ 22-dic-2026: binance.vision está bloqueado en el sandbox de pruebas; en
   GitHub Actions sí se alcanza. Cada TF falla de forma aislada (_pendiente)
   sin tumbar el resto.
"""
from __future__ import annotations
import pandas as pd

from . import precio
from ..indicadores import bitman
from ..indicadores import koncorde as koncorde_mod

# etiqueta visible -> (intervalo binance, límite de velas, regla de resampleo | None)
_TFS = [
    ("1H", "1h", 1000, None),
    ("4H", "4h", 1000, None),
    ("1D", "1d", 1000, None),
    ("1S", "1w", 1000, None),
    ("2S", "1d", 1000, "2W-MON"),
    ("1M", "1M", 1000, None),
]


def _resample(df: pd.DataFrame, regla: str) -> pd.DataFrame:
    return pd.DataFrame({
        "open": df["open"].resample(regla).first(),
        "high": df["high"].resample(regla).max(),
        "low": df["low"].resample(regla).min(),
        "close": df["close"].resample(regla).last(),
        "volume": df["volume"].resample(regla).sum(),
    }).dropna()


def fetch(symbol: str | None = None) -> dict:
    out: dict = {}
    cache: dict = {}   # evita bajar 1d dos veces (1D y 2S lo comparten)
    for etiqueta, interval, limite, regla in _TFS:
        try:
            if interval not in cache:
                cache[interval] = precio.a_dataframe(
                    precio.fetch(symbol=symbol, interval=interval, limit=limite))
            df = cache[interval]
            if regla:
                df = _resample(df, regla)
            b = bitman.paquete(df)
            if "_error" in b:
                out[etiqueta] = {"_pendiente": True, "_motivo": b["_error"]}
                continue
            try:
                b["koncorde"] = koncorde_mod.paquete(df)
            except Exception as e:
                b["koncorde"] = {"_error": str(e)[:80]}
            out[etiqueta] = b
        except Exception as e:
            out[etiqueta] = {"_pendiente": True, "_motivo": str(e)[:100]}
    return out
