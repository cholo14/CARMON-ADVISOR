"""Motor de régimen CARMON — las 6 condiciones + confirmación de 3 días."""
from __future__ import annotations
import datetime as dt

from .. import load_config
from ..cache import leer, escribir

_HIST = "regimen_hist"


def _ev(v, m):
    return v is not None and v >= m


def _medias_pack(cierres):
    """Calcula las métricas de precio que necesita el régimen desde una serie de cierres diarios."""
    import pandas as pd  # noqa
    precio = float(cierres.iloc[-1])
    def sma(n):
        return float(cierres.iloc[-n:].mean()) if len(cierres) >= n else None
    s365, s90 = sma(365), sma(90)
    pend = None
    if len(cierres) >= 104:
        hoy = cierres.iloc[-90:].mean(); antes = cierres.iloc[-104:-14].mean()
        pend = float(hoy / antes - 1) if antes else None
    ret = float(cierres.iloc[-1] / cierres.iloc[-29] - 1) if len(cierres) > 28 else None
    return {"precio": precio, "sma365": s365, "sma90": s90,
            "sma365_dist": (precio / s365 - 1) if s365 else None,
            "sma90_dist": (precio / s90 - 1) if s90 else None,
            "sma90_pendiente_14d": pend, "retorno_28d": ret}


def scorecard(medias, young_mvrv_7d, lth_sopr_7d) -> dict:
    cfg = load_config()["regimen"]["condiciones"]
    valores = {"sma365_dist": medias.get("sma365_dist"), "sma90_dist": medias.get("sma90_dist"),
               "sma90_pendiente": medias.get("sma90_pendiente_14d"), "retorno_28d": medias.get("retorno_28d"),
               "young_mvrv_7d": young_mvrv_7d, "lth_sopr_7d": lth_sopr_7d}
    detalle = {}
    for clave, spec in cfg.items():
        v = valores.get(clave)
        detalle[clave] = {"valor": v, "umbral": spec["min"], "cumple": _ev(v, spec["min"]), "desc": spec["desc"]}
    cumplidas = sum(1 for d in detalle.values() if d["cumple"])
    return {"detalle": detalle, "cumplidas": cumplidas, "de": 6,
            "faltan": [c for c, d in detalle.items() if not d["cumple"]]}


def _hist(cumplidas: int):
    hoy = dt.date.today().isoformat()
    h = (leer(_HIST) or {"data": []})["data"]
    h = [x for x in h if x["fecha"] != hoy]
    h.append({"fecha": hoy, "cumplidas": cumplidas})
    h = sorted(h, key=lambda x: x["fecha"])[-10:]
    escribir(_HIST, h)
    return h


def evaluar(medias, young_mvrv_7d=None, lth_sopr_7d=None) -> dict:
    sc = scorecard(medias, young_mvrv_7d, lth_sopr_7d)
    dc = load_config()["regimen"]["dias_confirmacion"]
    hist = _hist(sc["cumplidas"])
    ultimos = [x["cumplidas"] for x in hist[-dc:]]
    conf = len(ultimos) >= dc and all(c == 6 for c in ultimos)
    estado = "EXPANSIÓN" if (sc["cumplidas"] == 6 and conf) else ("PRE-EXPANSIÓN" if sc["cumplidas"] == 6 else "CONTRACCIÓN")
    return {**sc, "estado": estado, "confirmado_3d": conf, "hist_dias": ultimos}
