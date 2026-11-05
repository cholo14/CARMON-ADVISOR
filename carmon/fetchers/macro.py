"""Fetcher MACRO — FRED SIN CLAVE (fredgraph CSV) + Yahoo (keyless)."""
from __future__ import annotations
import io
import csv
import requests

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
_UA = {"User-Agent": "Mozilla/5.0 (CARMON Advisor)"}
SERIES_FRED = {"bono_10y": "DGS10", "vix": "VIXCLS", "dxy": "DTWEXBGS", "hy_oas": "BAMLH0A0HYM2",
               "wti": "DCOILWTICO", "gli_walcl": "WALCL", "gli_rrp": "RRPONTSYD", "gli_tga": "WTREGEN"}
YAHOO_SYMBOLS = {"sp500": "^GSPC", "nasdaq": "^IXIC", "oro": "GC=F"}


def _fred_serie(sid: str, start: str = "2024-01-01"):
    r = requests.get(FRED_CSV, params={"id": sid, "cosd": start}, headers=_UA, timeout=20)
    r.raise_for_status()
    out = []
    for fila in list(csv.reader(io.StringIO(r.text)))[1:]:
        if len(fila) < 2 or fila[1] in (".", "", None):
            continue
        try:
            out.append((fila[0], float(fila[1])))
        except ValueError:
            continue
    return out


def _yahoo_cierres(symbol: str, rango: str = "1y"):
    r = requests.get(YAHOO.format(symbol=symbol), params={"range": rango, "interval": "1d"}, headers=_UA, timeout=20)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    ts = res["timestamp"]; cl = res["indicators"]["quote"][0]["close"]
    return [(t * 1000, c) for t, c in zip(ts, cl) if c is not None]


def fetch() -> dict:
    out = {"fred": {}, "yahoo": {}}
    for nombre, sid in SERIES_FRED.items():
        s = _fred_serie(sid)
        out["fred"][nombre] = {"ultimo": s[-1][1] if s else None, "fecha": s[-1][0] if s else None, "serie": s[-60:]}
    try:
        w = out["fred"]["gli_walcl"]["ultimo"]; rrp = out["fred"]["gli_rrp"]["ultimo"]; tga = out["fred"]["gli_tga"]["ultimo"]
        out["gli_us_net"] = (w - rrp - tga) if None not in (w, rrp, tga) else None
    except (KeyError, TypeError):
        out["gli_us_net"] = None
    for nombre, sym in YAHOO_SYMBOLS.items():
        out["yahoo"][nombre] = _yahoo_cierres(sym)
    return out
