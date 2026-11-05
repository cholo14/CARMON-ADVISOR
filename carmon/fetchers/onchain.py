"""
Fetcher ON-CHAIN — BRK / bitview.space (gratis, sin clave).
GET /api/series/{id}/day1/data. ids: lth_sopr, sth_sopr, lth/sth_realized_price, supply_in_profit.
Young MVRV = precio / sth_realized_price. ⚠️ Confirmar param de rango y forma en el primer run.
"""
from __future__ import annotations
import statistics
import requests

BASE = "https://bitview.space/api"
INDEX = "day1"
_UA = {"User-Agent": "Mozilla/5.0 (CARMON Advisor)"}
IDS = ["lth_sopr", "sth_sopr", "lth_realized_price", "sth_realized_price", "realized_price", "supply_in_profit"]


def _normaliza(j) -> list[float]:
    if isinstance(j, dict):
        j = j.get("data", j.get("values", []))
    out = []
    for item in j or []:
        if isinstance(item, (int, float)):
            out.append(float(item))
        elif isinstance(item, (list, tuple)) and item:
            out.append(float(item[-1]))
        elif isinstance(item, dict):
            for k in ("value", "v", "close"):
                if k in item:
                    out.append(float(item[k])); break
    return out


def _serie(sid: str, n: int = 40) -> list[float]:
    r = requests.get(f"{BASE}/series/{sid}/{INDEX}/data", params={"from": -n}, headers=_UA, timeout=20)
    r.raise_for_status()
    return _normaliza(r.json())


def _media_ult(s: list[float], n: int):
    return statistics.fmean(s[-n:]) if len(s) >= n else (s[-1] if s else None)


def fetch(precio_actual: float | None = None) -> dict:
    series = {sid: _serie(sid) for sid in IDS}
    sth_rp_7d = _media_ult(series["sth_realized_price"], 7)
    lth_sopr_7d = _media_ult(series["lth_sopr"], 7)
    young = (precio_actual / sth_rp_7d) if (precio_actual and sth_rp_7d) else None

    def ult(sid):
        return series[sid][-1] if series[sid] else None
    return {"young_mvrv_7d": young, "lth_sopr_7d": lth_sopr_7d, "sth_sopr": ult("sth_sopr"),
            "coste_lth": ult("lth_realized_price"), "coste_sth": ult("sth_realized_price"),
            "realized_price": ult("realized_price"), "supply_in_profit": ult("supply_in_profit"),
            "_fuente": "BRK/bitview"}


def manual(young_mvrv_7d: float, lth_sopr_7d: float, **extra) -> dict:
    return {"young_mvrv_7d": young_mvrv_7d, "lth_sopr_7d": lth_sopr_7d, "_fuente": "manual", **extra}
