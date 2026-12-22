"""
Mapa de liquidaciones APROXIMADO (gratis, sin heatmap de pago).

Estima dónde se acumulan liquidaciones de LARGOS (por debajo del precio) y de
CORTOS (por encima) a partir del precio + tramos de apalancamiento típicos.

⚠️ Es una APROXIMACIÓN por tramos, NO el heatmap real de Coinglass/CoinAnk
(ese usa la distribución real de posiciones, que es de pago). Da lo útil:
dónde está el combustible arriba/abajo. Encaja con el principio CARMON:
liquidaciones = confluencia OPCIONAL (afina el objetivo, nunca invalida).
"""
from __future__ import annotations

# (apalancamiento, peso relativo aprox del combustible en ese tramo)
TIERS = [(25, 0.30), (10, 0.28), (50, 0.24), (100, 0.18)]
MM = 0.005  # margen de mantenimiento aproximado


def niveles(precio: float, oi_usd: float | None = None) -> dict:
    """Niveles de liquidación estimados arriba (cortos) y abajo (largos)."""
    if not isinstance(precio, (int, float)) or precio <= 0:
        return {"_pendiente": True, "_motivo": "sin precio"}
    largos, cortos = [], []
    for lev, peso in TIERS:
        d = 1.0 / lev - MM                       # recorrido hasta la liquidación
        intens = round(peso * 100)
        largos.append({"precio": round(precio * (1 - d)), "lev": lev,
                       "dist_pct": round(-d * 100, 1), "intensidad": intens})
        cortos.append({"precio": round(precio * (1 + d)), "lev": lev,
                       "dist_pct": round(d * 100, 1), "intensidad": intens})
    largos.sort(key=lambda x: -x["precio"])       # de más cerca a más lejos (abajo)
    cortos.sort(key=lambda x: x["precio"])         # de más cerca a más lejos (arriba)
    return {
        "precio": round(precio),
        "largos": largos,                          # combustible por DEBAJO (barren largos)
        "cortos": cortos,                          # combustible por ENCIMA (barren cortos)
        "oi_usd": oi_usd,
        "_nota": "aproximación por tramos de apalancamiento (no es el heatmap real)",
    }
