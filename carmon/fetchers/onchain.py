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


def _lect_mvrv_z(z):
    if not isinstance(z, (int, float)):
        return "—"
    if z < 0:
        return "infravalorado — suelo histórico de ciclo"
    if z < 2:
        return "zona baja — acumulación"
    if z < 5:
        return "zona media-alta del ciclo"
    return "sobrecalentado — zona de techo histórica"


def _lect_puell(p):
    if not isinstance(p, (int, float)):
        return "—"
    if p < 0.5:
        return "mineros capitulando — suelo histórico"
    if p < 2:
        return "ingresos mineros normales"
    if p < 4:
        return "ingresos mineros calientes"
    return "sobreingresos — zona de techo"


def _ciclo_spot() -> dict:
    """Mini-ciclo on-chain (fondo, spot): MVRV-Z, Puell y capitulación minera (hash ribbons)."""
    z = _latest("mvrv_z")
    puell = _latest("puell_multiple")
    hr1m = _latest("hashrate_sma_1m")   # ≈ 30D
    hr2m = _latest("hashrate_sma_2m")   # ≈ 60D
    if isinstance(hr1m, (int, float)) and isinstance(hr2m, (int, float)):
        capit = hr1m < hr2m
        hr_estado = "capitulación" if capit else "estable"
        hr_lect = ("capitulación minera en curso — suele marcar suelos" if capit
                   else "mineros estables / recuperando")
    else:
        hr_estado = hr_lect = None
    return {"mvrv_z": z, "mvrv_z_lectura": _lect_mvrv_z(z),
            "puell": puell, "puell_lectura": _lect_puell(puell),
            "hashribbon": hr_estado, "hashribbon_lectura": hr_lect}


def _lect_sth_pl(r):
    if not isinstance(r, (int, float)):
        return "—"
    if r < 1:
        return "manos cortas en pérdidas — estrés (suele acompañar suelos)"
    if r < 2:
        return "equilibrio — mayoría ligeramente en beneficio"
    return "manos cortas holgadamente en beneficio"


def fetch(precio_actual: float | None = None) -> dict:
    coste_sth = _latest("sth_realized_price")
    coste_lth = _latest("lth_realized_price")
    realized = _latest("realized_price")
    lth_sopr_7d = _latest("lth_sopr_1w")      # SOPR LTH, ventana 1 semana (≈ "7D")
    sth_sopr = _latest("sth_sopr_1w")
    supply_in_profit = _latest("supply_in_profit")
    # STH beneficio/pérdida: ratio oferta STH en beneficio / en pérdida (checkonchain: cruza 1)
    sth_pin = _latest("sth_supply_in_profit")
    sth_lin = _latest("sth_supply_in_loss")
    sth_pl = (sth_pin / sth_lin) if (isinstance(sth_pin, (int, float)) and sth_lin) else None
    young = (precio_actual / coste_sth) if (precio_actual and coste_sth) else None
    return {"young_mvrv_7d": young, "lth_sopr_7d": lth_sopr_7d, "sth_sopr": sth_sopr,
            "coste_lth": coste_lth, "coste_sth": coste_sth, "realized_price": realized,
            "supply_in_profit": supply_in_profit,
            "sth_pl_ratio": sth_pl, "sth_pl_lectura": _lect_sth_pl(sth_pl),
            "ciclo_spot": _ciclo_spot(), "_fuente": "BRK/bitview"}


def manual(young_mvrv_7d: float, lth_sopr_7d: float, **extra) -> dict:
    return {"young_mvrv_7d": young_mvrv_7d, "lth_sopr_7d": lth_sopr_7d, "_fuente": "manual", **extra}
