"""Fetcher de FLUJOS ETF — Farside (público). Negativos entre paréntesis, "-"=0. ⚠️ Cloudflare puede dar 403."""
from __future__ import annotations
import io
import re
import requests
import pandas as pd

URL = "https://farside.co.uk/btc/"
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"}
_FECHA = re.compile(r"^\d{1,2}\s+[A-Za-z]{3}\s+\d{4}$")


def _num(x):
    s = str(x).strip()
    if s in ("-", "", "nan", "None"):
        return 0.0
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "").replace("$", "")
    try:
        v = float(s)
        return -v if neg else v
    except ValueError:
        return None


def fetch() -> dict:
    r = requests.get(URL, headers=_UA, timeout=25)
    r.raise_for_status()
    df = max(pd.read_html(io.StringIO(r.text)), key=len)
    df.columns = [str(c[-1]) if isinstance(c, tuple) else str(c) for c in df.columns]
    col_fecha = df.columns[0]
    col_total = next((c for c in df.columns if c.strip().lower() == "total"), df.columns[-1])
    filas = df[df[col_fecha].astype(str).str.strip().str.match(_FECHA)].copy()
    if filas.empty:
        return {"_error": "sin filas diarias en Farside"}
    filas["_total"] = filas[col_total].map(_num)
    filas = filas.dropna(subset=["_total"])
    ultima = filas.iloc[-1]
    etfs = [c for c in df.columns if c not in (col_fecha, col_total)]
    return {"fecha": str(ultima[col_fecha]), "neto_dia": float(ultima["_total"]),
            "neto_5d": float(filas["_total"].tail(5).sum()),
            "por_etf": {c: _num(ultima[c]) for c in etfs}, "_fuente": "Farside"}
