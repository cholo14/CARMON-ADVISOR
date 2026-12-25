"""
Calendario macro + cripto de alto impacto (CARMON) — inspirado en el dashboard viejo.

Dos salidas:
  · proximos  → catalizadores que vienen (fecha · impacto · tipo · reacción esperada).
  · pasados   → backtest "qué pasó": efecto REAL en BTC a 3 días de cada evento.

Casi todo KEYLESS:
  · Cripto (vencimientos de opciones, cierre de trimestre) → se calculan.
  · FOMC → fechas OFICIALES fijadas (federalreserve.gov, 2026-2027).
  · NFP (1er viernes) e ISM (1er día hábil) → se calculan exactos.
  · CPI / PCE / PIB → fecha APROXIMADA (confirmar en calendario oficial).
El backtest sale del precio diario (binance.vision), no necesita nada más.
"""
from __future__ import annotations
import datetime as dt

# FOMC — día de DECISIÓN (2º día de la reunión). Fuente: federalreserve.gov
_FOMC = [
    (2026, 1, 28), (2026, 3, 18), (2026, 4, 29), (2026, 6, 17),
    (2026, 7, 29), (2026, 9, 16), (2026, 10, 28), (2026, 12, 9),
    (2027, 1, 27), (2027, 3, 17), (2027, 4, 28), (2027, 6, 9),
    (2027, 7, 28), (2027, 9, 15), (2027, 10, 27), (2027, 11, 17),
]

REACCION = {
    "FOMC": "Hawkish (tipos altos / tono duro) → USD arriba, presión BAJISTA; dovish (recorte / suaviza) → ALCISTA.",
    "ACTA": "Acta hawkish → BAJISTA; dovish → ALCISTA. Confirma el tono de la reunión.",
    "CPI": "CPI > consenso (inflación caliente) → tipos arriba, BAJISTA; < consenso (alivio) → ALCISTA.",
    "PCE": "La inflación que mira la Fed. Por encima del consenso → BAJISTA; por debajo → ALCISTA.",
    "NFP": "Empleo muy fuerte → tipos altos, BAJISTA; muy débil → ALCISTA (ojo: señal de recesión).",
    "ISM": "ISM fuerte (>50 y subiendo) → risk-on; débil → risk-off.",
    "GDP": "PIB fuerte → risk-on; débil → risk-off / miedo.",
    "OPEX": "Vencimiento de opciones: imán hacia el max pain y volatilidad al soltar tras el vencimiento.",
    "OPEXQ": "Vencimiento TRIMESTRAL (grande): mucho OI vence → volatilidad y posible giro de corto plazo.",
    "QEND": "Cierre de trimestre: rebalanceo institucional, movimientos técnicos de fin de periodo.",
}


def _last_day(y, m):
    return dt.date(y, 12, 31) if m == 12 else dt.date(y, m + 1, 1) - dt.timedelta(days=1)


def _first_friday(y, m):
    d = dt.date(y, m, 1)
    while d.weekday() != 4:
        d += dt.timedelta(days=1)
    return d


def _last_friday(y, m):
    d = _last_day(y, m)
    while d.weekday() != 4:
        d -= dt.timedelta(days=1)
    return d


def _first_biz(y, m):
    d = dt.date(y, m, 1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def _weekday_near(y, m, day):
    d = dt.date(y, m, day)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def _eventos_mes(y, m):
    """Todos los eventos (fecha, nombre, tipo, impacto, clave) de un mes."""
    ev = []
    ev.append((_first_friday(y, m), "Datos de empleo (NFP)", "macro", "alto", "NFP"))
    ev.append((_first_biz(y, m), "ISM manufacturero", "macro", "medio", "ISM"))
    ev.append((_weekday_near(y, m, 13), "Dato de inflación CPI", "macro", "alto", "CPI"))
    ev.append((_weekday_near(y, m, 27), "Inflación PCE (la que mira la Fed)", "macro", "medio", "PCE"))
    if m in (1, 4, 7, 10):
        ev.append((_weekday_near(y, m, 30), "PIB trimestral (avance)", "macro", "medio", "GDP"))
    # Opciones BTC: último viernes. Trimestral (mar/jun/sep/dic) = grande.
    lf = _last_friday(y, m)
    if m in (3, 6, 9, 12):
        ev.append((lf, "Vencimiento trimestral de opciones BTC y ETH", "cripto", "alto", "OPEXQ"))
        ev.append((_last_day(y, m), "Cierre de trimestre: rebalanceo institucional", "cripto", "medio", "QEND"))
    else:
        ev.append((lf, "Vencimiento mensual de opciones BTC", "cripto", "medio", "OPEX"))
    return ev


def _fomc_eventos(desde, hasta):
    out = []
    for (y, m, d) in _FOMC:
        fe = dt.date(y, m, d)
        if desde <= fe <= hasta:
            out.append((fe, "Decisión de tipos FOMC", "macro", "alto", "FOMC"))
        acta = fe + dt.timedelta(days=21)      # Acta ~3 semanas después
        if desde <= acta <= hasta:
            out.append((acta, "Acta de la Fed (FOMC)", "macro", "medio", "ACTA"))
    return out


def _todos(desde, hasta):
    ev = []
    y, m = desde.year, desde.month
    while dt.date(y, m, 1) <= hasta:
        for e in _eventos_mes(y, m):
            if desde <= e[0] <= hasta:
                ev.append(e)
        m += 1
        if m > 12:
            m = 1; y += 1
    ev += _fomc_eventos(desde, hasta)
    return ev


def _efecto(pct):
    if pct is None:
        return None
    return "ayudó" if pct > 1.5 else "perjudicó" if pct < -1.5 else "neutral"


def fetch(closes: dict | None = None, hoy: dt.date | None = None,
          dias_adelante: int = 50, dias_atras: int = 45) -> dict:
    """closes: {date: close_diario} para el backtest (opcional)."""
    hoy = hoy or dt.datetime.utcnow().date()
    desde, hasta = hoy - dt.timedelta(days=dias_atras), hoy + dt.timedelta(days=dias_adelante)
    ev = _todos(desde, hasta)

    proximos = []
    for fe, nom, tipo, imp, clave in sorted([e for e in ev if e[0] >= hoy], key=lambda x: x[0]):
        proximos.append({"en": (fe - hoy).days, "fecha": fe.isoformat(), "evento": nom,
                         "impacto": imp, "tipo": tipo, "reaccion": REACCION.get(clave, "")})

    pasados = []
    for fe, nom, tipo, imp, clave in sorted([e for e in ev if e[0] < hoy], key=lambda x: x[0], reverse=True):
        btc3d = None
        if closes:
            c0 = closes.get(fe.isoformat())
            c3 = closes.get((fe + dt.timedelta(days=3)).isoformat())
            if c0 and c3:
                btc3d = round((c3 / c0 - 1) * 100, 1)
        pasados.append({"hace": (hoy - fe).days, "fecha": fe.isoformat(), "evento": nom,
                        "tipo": tipo, "btc3d": btc3d, "efecto": _efecto(btc3d)})
    return {"proximos": proximos[:14], "pasados": pasados[:12],
            "_nota": "fechas CPI/PCE/PIB aproximadas; FOMC y cripto exactas"}
