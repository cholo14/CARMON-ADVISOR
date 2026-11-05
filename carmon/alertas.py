"""Módulo de ALERTAS — el "modo activado". Decide qué hace saltar el móvil. Deduplicado."""
from __future__ import annotations
from dataclasses import dataclass

from . import load_config
from .cache import leer, escribir

_ESTADO = "alertas_estado"
_ICONO = {"info": "🔵", "aviso": "🟡", "urgente": "🔴"}


@dataclass
class Alerta:
    tipo: str
    severidad: str
    titulo: str
    detalle: str

    def linea(self) -> str:
        return f"{_ICONO.get(self.severidad, '•')} {self.titulo} — {self.detalle}"


def _niveles(cfg, snap):
    niveles = dict(cfg["niveles_ref"])
    clave = snap.get("bloques", {}).get("ficha", {}).get("nivel_clave")
    if clave:
        niveles["nivel_clave_ficha"] = clave
    return niveles


def evaluar(snap: dict) -> list[Alerta]:
    cfg = load_config(); acfg = cfg["alertas"]
    ant = (leer(_ESTADO) or {}).get("data", {}); new = {}; disp = []
    b = snap.get("bloques", {}); precio = b.get("medias", {}).get("precio")

    if precio:
        niveles = _niveles(cfg, snap); umbral = acfg["nivel_cercano"]["umbral_pct"]
        permitidos = set(acfg["nivel_cercano"]["niveles"]) | {"nivel_clave_ficha"}
        cerca = []
        for nombre, nivel in niveles.items():
            if nombre not in permitidos or not nivel:
                continue
            dist = abs(precio / nivel - 1)
            if dist <= umbral:
                cerca.append(nombre)
                if ant.get(f"nivel_{nombre}") != "cerca":
                    disp.append(Alerta("nivel_cercano", acfg["nivel_cercano"]["severidad"],
                                       f"Precio tocando {nombre}", f"${precio:,.0f} a {dist*100:.2f}% de ${nivel:,.0f}"))
        for nombre in niveles:
            new[f"nivel_{nombre}"] = "cerca" if nombre in cerca else "lejos"

    reg = b.get("regimen")
    if reg:
        firma = f"{reg['estado']}·{reg['cumplidas']}/6"; new["regimen"] = firma
        if ant.get("regimen") and ant["regimen"] != firma:
            disp.append(Alerta("cambio_regimen", acfg["cambio_regimen"]["severidad"], "Cambio de régimen", f"{ant['regimen']} → {firma}"))

    avz = b.get("avizor", {}); funding = avz.get("funding") if isinstance(avz, dict) else None
    if funding is not None:
        cargado = abs(funding) >= acfg["funding_cargado"]["umbral"]; new["funding"] = "cargado" if cargado else "normal"
        if cargado and ant.get("funding") != "cargado":
            disp.append(Alerta("funding_cargado", acfg["funding_cargado"]["severidad"], "Funding cargado (riesgo barrido)",
                               f"{funding*100:.3f}%/8h · {'largos pagan' if funding>0 else 'cortos pagan'}"))
    sesgo = avz.get("sesgo") if isinstance(avz, dict) else None
    if sesgo:
        new["avizor_sesgo"] = sesgo
        if ant.get("avizor_sesgo") and ant["avizor_sesgo"] != sesgo:
            disp.append(Alerta("avizor_sesgo", acfg["avizor_sesgo"]["severidad"], "El avizor cambia de sesgo", f"{ant['avizor_sesgo']} → {sesgo}"))

    rng = b.get("ficha", {}).get("rango") if isinstance(b.get("ficha"), dict) else None
    if rng and rng.get("estado"):
        est = rng["estado"]; new["rango"] = est
        if est.startswith("ROTURA") and ant.get("rango") != est:
            disp.append(Alerta("rotura_rango_4h", acfg["rotura_rango_4h"]["severidad"], "Rotura de rango 4H", est))

    escribir(_ESTADO, {**ant, **new})
    return disp


def resumen(alertas):
    if not alertas:
        return None
    alertas = sorted(alertas, key=lambda a: {"urgente": 0, "aviso": 1, "info": 2}[a.severidad])
    cab = "⚡ CARMON — alerta" if len(alertas) == 1 else f"⚡ CARMON — {len(alertas)} alertas"
    return cab + "\n" + "\n".join(a.linea() for a in alertas)
