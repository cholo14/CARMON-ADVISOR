"""
Fear & Greed Index — alternative.me (gratis, sin clave). Capa de sentimiento (Molina).

Contrarian: miedo extremo = suelo emocional (alcista); codicia extrema = techo (bajista).
Degrada a {"_error": ...} sin romper el job.
"""
from __future__ import annotations
import requests

URL = "https://api.alternative.me/fng/"

_CLASIF_ES = {
    "Extreme Fear": "miedo extremo", "Fear": "miedo",
    "Neutral": "neutral", "Greed": "codicia", "Extreme Greed": "codicia extrema",
}


def _contrarian(v: int) -> str:
    if v <= 25:
        return "alcista"      # miedo (extremo) → contrarian alcista
    if v >= 75:
        return "bajista"      # codicia (extrema) → contrarian bajista
    return "neutral"


def fetch(limit: int = 8) -> dict:
    r = requests.get(URL, params={"limit": limit, "format": "json"}, timeout=15)
    r.raise_for_status()
    data = r.json().get("data", [])
    if not data:
        return {"_error": "fng sin datos"}
    hoy = data[0]
    valor = int(hoy.get("value"))
    clasif_en = hoy.get("value_classification", "")
    ayer = int(data[1].get("value")) if len(data) > 1 else None
    sem = int(data[7].get("value")) if len(data) > 7 else None
    tend = None
    if ayer is not None:
        tend = "subiendo" if valor > ayer else "bajando" if valor < ayer else "plano"
    return {"fng": valor, "clasif": _CLASIF_ES.get(clasif_en, clasif_en.lower()),
            "fng_ayer": ayer, "fng_7d": sem, "tendencia": tend,
            "contrarian": _contrarian(valor), "_fuente": "alternative.me"}
