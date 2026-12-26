"""Fetcher MACRO — FRED SIN CLAVE (fredgraph CSV) + índices (Yahoo → respaldo Stooq).

Yahoo bloquea a menudo las IPs de GitHub Actions → si falla, caemos a Stooq (CSV gratis).
"""
from __future__ import annotations
import io
import csv
import datetime as dt
import requests

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
STOOQ = "https://stooq.com/q/d/l/"
# UA de navegador real (Yahoo rechaza UAs "raros")
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
SERIES_FRED = {"bono_10y": "DGS10", "vix": "VIXCLS", "dxy": "DTWEXBGS", "hy_oas": "BAMLH0A0HYM2",
               "wti": "DCOILWTICO", "gli_walcl": "WALCL", "gli_rrp": "RRPONTSYD", "gli_tga": "WTREGEN"}
YAHOO_SYMBOLS = {"sp500": "^GSPC", "nasdaq": "^IXIC", "oro": "GC=F"}
STOOQ_SYMBOLS = {"sp500": "^spx", "nasdaq": "^ndq", "oro": "xauusd"}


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


def _stooq_cierres(sym: str):
    hoy = dt.date.today(); desde = hoy - dt.timedelta(days=400)
    r = requests.get(STOOQ, params={"s": sym, "i": "d", "d1": desde.strftime("%Y%m%d"),
                                    "d2": hoy.strftime("%Y%m%d")}, headers=_UA, timeout=20)
    r.raise_for_status()
    out = []
    for fila in list(csv.reader(io.StringIO(r.text)))[1:]:  # Date,Open,High,Low,Close,Volume
        if len(fila) < 5:
            continue
        try:
            ts = int(dt.datetime.strptime(fila[0], "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
            out.append((ts, float(fila[4])))
        except (ValueError, IndexError):
            continue
    return out


FRED_INDICE = {"sp500": "SP500", "nasdaq": "NASDAQCOM"}  # FRED tiene S&P y Nasdaq en diario


def _fred_cierres(sid: str):
    """Cierres diarios de un índice vía FRED (la fuente más fiable en GitHub)."""
    out = []
    for fecha, val in _fred_serie(sid):
        try:
            ts = int(dt.datetime.strptime(fecha, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
            out.append((ts, val))
        except ValueError:
            continue
    return out


def _indice_cierres(nombre: str, yahoo_sym: str):
    """Cierres diarios: Yahoo → Stooq → FRED (FRED es el que seguro funciona en GitHub)."""
    for fuente in (
        lambda: _yahoo_cierres(yahoo_sym),
        lambda: _stooq_cierres(STOOQ_SYMBOLS.get(nombre, "")),
        lambda: _fred_cierres(FRED_INDICE[nombre]) if nombre in FRED_INDICE else [],
    ):
        try:
            v = fuente()
            if v:
                return v
        except Exception:  # noqa: BLE001
            continue
    return []


def fetch() -> dict:
    out = {"fred": {}, "yahoo": {}}
    for nombre, sid in SERIES_FRED.items():
        try:
            s = _fred_serie(sid)
        except Exception:  # noqa: BLE001 — una serie caída NO tumba el bloque entero
            s = []
        out["fred"][nombre] = {"ultimo": s[-1][1] if s else None, "fecha": s[-1][0] if s else None, "serie": s[-60:]}
    try:
        w = out["fred"]["gli_walcl"]["ultimo"]; rrp = out["fred"]["gli_rrp"]["ultimo"]; tga = out["fred"]["gli_tga"]["ultimo"]
        out["gli_us_net"] = (w - rrp - tga) if None not in (w, rrp, tga) else None
    except (KeyError, TypeError):
        out["gli_us_net"] = None
    for nombre, sym in YAHOO_SYMBOLS.items():
        out["yahoo"][nombre] = _indice_cierres(nombre, sym)
    return out
