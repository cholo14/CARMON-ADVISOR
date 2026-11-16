"""
Fetcher ON-CHAIN — BRK / bitview.space (gratis, sin clave).
API nueva (16-nov-2026): GET /api/series/{id}/day1/latest → devuelve un NÚMERO pelado.
SOPR ahora con sufijo de ventana: lth_sopr_1w / sth_sopr_1w (ya no 'lth_sopr' a secas).
Young MVRV = precio / coste STH (sth_realized_price). Todo degrada a None sin romper.
"""
from __future__ import annotations
import requests

BASE = "https://bitview.space/api"
INDEX = "day1"
_UA = {"User-Agent": "Mozilla/5.0 (CARMON Advisor)"}


def _latest(sid: str):
    """Último valor de una serie. Devuelve float o None (la API responde un número pelado)."""
    try:
        r = requests.get(f"{BASE}/series/{sid}/{INDEX}/latest", headers=_UA, timeout=20)
        r.raise_for_status()
        return float(r.text.strip())
    except Exception:  # noqa: BLE001 — on-chain es complemento, nunca tumba el job
        return None


def fetch(precio_actual: float | None = None) -> dict:
    coste_sth = _latest("sth_realized_price")
    coste_lth = _latest("lth_realized_price")
    realized = _latest("realized_price")
    lth_sopr_7d = _latest("lth_sopr_1w")      # SOPR LTH, ventana 1 semana (≈ "7D")
    sth_sopr = _latest("sth_sopr_1w")
    supply_in_profit = _latest("supply_in_profit")
    young = (precio_actual / coste_sth) if (precio_actual and coste_sth) else None
    return {"young_mvrv_7d": young, "lth_sopr_7d": lth_sopr_7d, "sth_sopr": sth_sopr,
            "coste_lth": coste_lth, "coste_sth": coste_sth, "realized_price": realized,
            "supply_in_profit": supply_in_profit, "_fuente": "BRK/bitview"}


def manual(young_mvrv_7d: float, lth_sopr_7d: float, **extra) -> dict:
    return {"young_mvrv_7d": young_mvrv_7d, "lth_sopr_7d": lth_sopr_7d, "_fuente": "manual", **extra}
