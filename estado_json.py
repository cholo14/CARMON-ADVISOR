"""
Genera estado.json para el dashboard CARMONTRADEGAR.

Reúne, desde el MISMO motor del informe (sin duplicar lógica): veredicto de
confluencia (6 capas), sesgo avizor, aviso Koncorde, tabla MTF, escáner D/S
(MAGO+Koncorde) y mapa de liquidaciones estimado. Se publica cada hora; el
dashboard lo lee (ver LEEME para el hosting/CORS).

Uso: python -m carmon.run estado   →   escribe estado.json
"""
from __future__ import annotations
import json
import datetime as dt

from . import plantilla
from .run_fetch import recoger
from .escaner import escanear_completo
from .fetchers import liquidaciones, precio as _precio_f
from .indicadores import confluencia as _conf


def _confluencia_zonas(precio):
    """Zonas S/R + EMAs (1W/1D/4H) para los niveles; None si falla."""
    try:
        dfs = {"1W": _precio_f.a_dataframe(_precio_f.fetch(interval="1w", limit=260)),
               "1D": _precio_f.a_dataframe(_precio_f.fetch(interval="1d", limit=400)),
               "4H": _precio_f.a_dataframe(_precio_f.fetch(interval="4h", limit=400))}
        return _conf.mapa(dfs, precio)
    except Exception:  # noqa: BLE001
        return None


def generar(informe: str = "diario", snap: dict | None = None) -> dict:
    snap = snap or recoger(informe=informe)
    precio = plantilla._precio(snap)
    # Asegurar confluencia (niveles S/R) aunque el snap venga pelado (p.ej. run horario)
    if not plantilla._b(snap, "confluencia").get("zonas") and isinstance(precio, (int, float)):
        z = _confluencia_zonas(precio)
        if z:
            snap.setdefault("bloques", {})["confluencia"] = {"zonas": z}
    votos, sesgo, na, nb = plantilla._votos(snap)
    sr = plantilla._zonas_sr(snap)
    av = plantilla._b(snap, "avizor")
    konc = plantilla._b(snap, "koncorde")
    mtf = plantilla._b(snap, "tecnico_mtf")
    at = plantilla._b(snap, "atas")

    def _zona(z):
        return z["precio"] if z else None

    mtf_out = {}
    for tf in plantilla._TF_ORDEN:
        v = mtf.get(tf)
        if not v or v.get("_pendiente"):
            continue
        mtf_out[tf] = {
            "ao": v.get("ao"), "ao_color": v.get("ao_color"),
            "adx": v.get("adx"), "sqz": v.get("sqz"), "sqz_color": v.get("sqz_color"),
            "bbwp": v.get("bbwp"), "ml": (v.get("ml_rsi") or {}).get("estado"),
            "koncorde": (v.get("koncorde") or {}).get("estado"),
        }

    return {
        "generado": dt.datetime.utcnow().isoformat() + "Z",
        "precio": precio,
        "veredicto": {
            "sesgo": sesgo, "a": na, "b": nb,
            "capas": [{"capa": c, "voto": v} for c, v in votos],
        },
        "avizor": {"sesgo": av.get("sesgo"), "funding": av.get("funding"),
                   "oi_chg": av.get("oi_chg_24h"), "cvd_divergencia": av.get("cvd_divergencia")},
        "atas": {"estado": at.get("estado"), "veredicto": at.get("veredicto")} if at and not at.get("_pendiente") else None,
        "koncorde": {"estado": konc.get("estado")},
        "mtf": mtf_out,
        "escaner": escanear_completo(),
        "liquidaciones": liquidaciones.niveles(precio, av.get("oi_usd") if isinstance(av, dict) else None),
        "niveles": {
            "soporte": _zona(sr.get("sop_cerca")) if sr else None,
            "resistencia": _zona(sr.get("res_cerca")) if sr else None,
            "sop_fuerte": _zona(sr.get("sop_fuerte")) if sr else None,
            "res_fuerte": _zona(sr.get("res_fuerte")) if sr else None,
        },
    }


def escribir(ruta: str = "estado.json", informe: str = "diario", snap: dict | None = None) -> str:
    estado = generar(informe, snap=snap)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)
    return ruta
