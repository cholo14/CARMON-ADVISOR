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

    # ── Voz accionable + lecturas (como el informe de Telegram) ──
    estado_reg, n6 = plantilla._estado(snap)
    try:
        cambios = plantilla._cambios_tg(snap, "dashboard")   # caché propia, no pisa los informes
    except Exception:  # noqa: BLE001
        cambios = ""
    fl = av.get("funding_lectura")
    funding_lect = {"neutral": "sin tensión de apalancamiento",
                    "ligero": "sesgo ligero, sin tensión",
                    "cargado": "⚠️ apalancamiento tenso, riesgo de barrido"}.get(fl, "—")
    oi = av.get("oi_chg_24h")
    oi_lect = ("respaldado: entra dinero nuevo" if isinstance(oi, (int, float)) and oi > 0.01
               else "desapalancando: se cierran posiciones" if isinstance(oi, (int, float)) and oi < -0.01
               else "plano")
    try:
        ciclo_flujo = plantilla._molina_veredicto(snap)
    except Exception:  # noqa: BLE001
        ciclo_flujo = None
    lecturas = {
        "que_hago": plantilla._que_hago(snap),
        "cambios": cambios,
        "regimen": f"{estado_reg} ({n6}/6)",
        "regimen_que_es": plantilla._que_es_regimen(estado_reg),
        "avizor_canto": av.get("cvd_divergencia"),
        "funding": funding_lect,
        "oi": oi_lect,
        "ciclo_flujo": ciclo_flujo,
    }

    # ── Escenarios A/B/C + Plan (mismo motor que el informe) ──
    def _z(k):
        zz = sr.get(k) if sr else None
        return plantilla._dolar(zz["precio"]) if zz else "s/d"

    escenarios = None
    if sr:
        if sesgo == "alcista":
            escenarios = {"sesgo": sesgo,
                "A": f"aguantar sobre {_z('sop_cerca')} y superar {_z('res_cerca')} → objetivo {_z('res_fuerte')}",
                "B": f"rechazo en {_z('res_cerca')} → corrección a {_z('sop_cerca')} (zona de compra)",
                "C": f"perder {_z('sop_fuerte')} con fuerza → tesis alcista anulada"}
        elif sesgo == "bajista":
            escenarios = {"sesgo": sesgo,
                "A": f"perder {_z('sop_cerca')} → objetivo {_z('sop_fuerte')}",
                "B": f"defensa de {_z('sop_cerca')} → rebote a {_z('res_cerca')} (sin cambio de fondo)",
                "C": f"recuperar {_z('res_fuerte')} con fuerza → tesis bajista anulada"}
        else:
            escenarios = {"sesgo": sesgo,
                "A": f"rango entre {_z('sop_cerca')} (soporte) y {_z('res_cerca')} (resistencia)",
                "B": f"ruptura alcista sobre {_z('res_cerca')} → {_z('res_fuerte')}",
                "C": f"ruptura bajista bajo {_z('sop_cerca')} → {_z('sop_fuerte')}"}
    try:
        plan_base = plantilla._directriz(snap)
    except Exception:  # noqa: BLE001
        plan_base = ""
    if sr and sesgo == "alcista":
        plan_extra = f"Acumular por tramos en {_z('sop_cerca')}; invalidación {_z('sop_fuerte')}. No perseguir sobre {_z('res_cerca')}."
    elif sr and sesgo == "bajista":
        plan_extra = f"Preservar liquidez; DCA spot solo en soportes fuertes ({_z('sop_fuerte')}). Nada de cuchillos."
    elif sr:
        plan_extra = f"Operar el rango {_z('sop_cerca')}–{_z('res_cerca')}; esperar ruptura confirmada."
    else:
        plan_extra = "Esperar confirmación de estructura."
    plan = (plan_base + " " + plan_extra).replace("**", "").strip()

    # ── On-chain, dominancia, régimen (detalle), % del día ──
    oc = plantilla._b(snap, "onchain"); se = plantilla._b(snap, "sentimiento")
    onchain = {"coste_sth": oc.get("coste_sth"), "coste_lth": oc.get("coste_lth"),
               "sopr": oc.get("lth_sopr_7d"), "mvrv": oc.get("young_mvrv_7d"),
               "sth_pl": oc.get("sth_pl_ratio"), "sth_pl_lectura": oc.get("sth_pl_lectura"),
               "fng": se.get("fng"), "fng_clasif": se.get("clasif")}
    ciclo_spot = oc.get("ciclo_spot") or None

    # ── Macro: DXY + VIX (del bloque macro/FRED) para el tablero ──
    mac = plantilla._b(snap, "macro"); _fred = mac.get("fred") or {}

    def _mtrend(key):
        bl = _fred.get(key) or {}
        serie = bl.get("serie") or []
        ult = bl.get("ultimo")
        prev = serie[-6][1] if len(serie) >= 6 else (serie[0][1] if serie else None)
        chg = (ult / prev - 1) if (isinstance(ult, (int, float)) and isinstance(prev, (int, float)) and prev) else None
        return {"valor": ult, "chg": chg}

    macro_out = {"dxy": _mtrend("dxy"), "vix": _mtrend("vix")} if _fred else None
    dom = plantilla._b(snap, "dominancias")
    dominancia = {"btc_d": dom.get("btc_d"), "usdt_d": dom.get("usdt_d"), "cuadrante": dom.get("cuadrante")}
    reg = plantilla._b(snap, "regimen")
    condiciones = [{"desc": d.get("desc"), "valor": d.get("valor"), "cumple": bool(d.get("cumple"))}
                   for d in (reg.get("detalle") or {}).values()]
    regimen = {"estado": estado_reg, "n": n6, "condiciones": condiciones}

    # ── Flujos / demanda real: ETF spot + stablecoins (confluencia de fondo) ──
    etf_b = plantilla._b(snap, "etf")
    etf_out = None
    if etf_b and not etf_b.get("_error"):
        n5 = etf_b.get("neto_5d"); nd = etf_b.get("neto_dia")
        if isinstance(n5, (int, float)):
            etf_lect = ("demanda institucional comprando (5 días en positivo)" if n5 > 0
                        else "demanda institucional vendiendo (salidas netas 5 días)" if n5 < 0
                        else "demanda plana")
        else:
            etf_lect = "—"
        por = etf_b.get("por_etf") or {}
        top = sorted(((k, v) for k, v in por.items() if isinstance(v, (int, float)) and v),
                     key=lambda kv: abs(kv[1]), reverse=True)[:3]
        etf_out = {"neto_dia": nd, "neto_5d": n5, "fecha": etf_b.get("fecha"),
                   "lectura": etf_lect, "top": [{"etf": k, "flujo": v} for k, v in top]}
    sc_b = plantilla._b(snap, "stablecoins")
    stablecoins_out = None
    if sc_b and not sc_b.get("_error"):
        stablecoins_out = {"total": sc_b.get("total"), "chg_7d": sc_b.get("chg_7d"),
                           "chg_30d": sc_b.get("chg_30d"), "lectura": sc_b.get("lectura")}

    velas_serie = (plantilla._b(snap, "precio_serie") or {}).get("velas") or []
    _cl = [v[3] for v in velas_serie if len(v) >= 4]
    precio_chg = None
    if len(_cl) >= 2 and _cl[-2]:
        precio_chg = _cl[-1] / _cl[-2] - 1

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
        "precio_chg": precio_chg,
        "precio_serie": velas_serie,
        "lecturas": lecturas,
        "escenarios": escenarios,
        "plan": plan,
        "onchain": onchain,
        "ciclo_spot": ciclo_spot,
        "macro": macro_out,
        "dominancia": dominancia,
        "regimen": regimen,
        "etf": etf_out,
        "stablecoins": stablecoins_out,
        "calendario": plantilla._b(snap, "calendario") or None,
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
