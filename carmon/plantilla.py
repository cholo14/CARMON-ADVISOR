"""
Redactor LOCAL (modo gratis) — texto del informe desde el snapshot con PLANTILLAS.
Disciplina: lo que falta = "s/d". Cada bloque cierra con su LECTURA (qué significa).

Estructura 9-nov-2026: contenido claro y EXPLICADO, avizor como puzzle,
confluencia S/R+EMAs, Compras Spot (Fib) SOLO en semanal, directriz adaptada
al régimen, SIN pie/disclaimer.
Devuelve {"pdf": markdown, "telegram": corto}.
"""
from __future__ import annotations

from . import load_config
from .indicadores import confluencia


def _b(snap, nombre) -> dict:
    x = snap.get("bloques", {}).get(nombre, {})
    return x if isinstance(x, dict) and not (x.get("_error") or x.get("_pendiente")) else {}


def _dolar(v):
    return f"${v:,.0f}" if isinstance(v, (int, float)) else "s/d"


def _pct(v, signo=True):
    if not isinstance(v, (int, float)):
        return "s/d"
    return f"{v*100:+.2f}%" if signo else f"{v*100:.2f}%"


def _r(v, d=3):
    """Redondea un número para mostrarlo; 's/d' si no es numérico."""
    return f"{v:.{d}f}" if isinstance(v, (int, float)) else "s/d"


def _precio(snap):
    return _b(snap, "medias").get("precio")


def _estado(snap):
    reg = _b(snap, "regimen")
    return reg.get("estado", "s/d"), reg.get("cumplidas", "?")


# ───────────────────────── AVIZOR (puzzle explicado) ─────────────────────────
def _avizor_bloque(snap) -> str:
    av = _b(snap, "avizor")
    if not av:
        return "## 💸 Derivados (avizor · Coinalyze)\n\nAvizor: s/d.\n"
    # Funding — lectura del momento
    f = av.get("funding")
    fnd = f"{f*100:+.3f}%/8h ({av.get('funding_signo','—')})" if isinstance(f, (int, float)) else "s/d"
    fl = av.get("funding_lectura")
    fnd_lect = {"neutral": "sin tensión de apalancamiento",
                "ligero": "sesgo ligero, sin tensión",
                "cargado": "⚠️ apalancamiento tenso, riesgo de barrido"}.get(fl, "—")
    # OI — lectura del momento
    oi = av.get("oi_chg_24h")
    oi_s = f"{oi*100:+.1f}%" if isinstance(oi, (int, float)) else "s/d"
    oi_lect = ("respaldado: entra dinero nuevo" if isinstance(oi, (int, float)) and oi > 0.01 else
               "desapalancando: se cierran posiciones" if isinstance(oi, (int, float)) and oi < -0.01 else "plano")
    # CVD — quién empuja + divergencia (lo clave)
    csp, cfu = av.get("cvd_spot"), av.get("cvd_futs")
    cvd_val = (f"spot {csp:,.0f} · futs {cfu:,.0f}" if isinstance(csp, (int, float)) and isinstance(cfu, (int, float))
               else (f"{av.get('cvd_24h'):,.0f}" if isinstance(av.get("cvd_24h"), (int, float)) else "s/d"))
    diverg = av.get("cvd_divergencia", "s/d")
    # Liquidaciones — qué lado
    ll, ls = av.get("liq_long_24h"), av.get("liq_short_24h")
    if isinstance(ll, (int, float)) and isinstance(ls, (int, float)):
        lado = "más longs barridos" if ll > ls else "más shorts barridos" if ls > ll else "equilibrado"
        liqs = f"L {_dolar(ll)} · S {_dolar(ls)} → {lado}"
    else:
        liqs = "s/d"
    return (
        "## 💸 Derivados — avizor (Coinalyze)\n\n"
        "Se lee como un **TODO** (un puzzle). Lectura del momento:\n\n"
        "| Dato | Valor | Lectura ahora |\n|---|---|---|\n"
        f"| Funding | {fnd} | {fnd_lect} |\n"
        f"| Open Interest | {oi_s} | {oi_lect} |\n"
        f"| CVD (spot vs futuros) | {cvd_val} | {diverg} |\n"
        f"| Liquidaciones | {liqs} | dónde se barrió (contexto) |\n"
        f"\n> **Canto (el puzzle junto):** sesgo avizor **{av.get('sesgo','s/d')}**. "
        f"**¿Quién empuja?** {diverg}. "
        "La divergencia CVD se lee junto al OI — son lo que el gráfico NO muestra.\n"
    )


def _avizor_linea(av) -> str:
    f = av.get("funding")
    if not isinstance(f, (int, float)):
        return "Avizor: s/d."
    lect = av.get("funding_lectura", "—"); sesgo = av.get("sesgo", "—")
    oi = av.get("oi_chg_24h")
    oi_s = f" · OI {oi*100:+.1f}%" if isinstance(oi, (int, float)) else ""
    dv = av.get("cvd_divergencia")
    dv_s = f"\n{dv}" if dv and dv != "s/d" else ""
    return f"💸 Funding **{f*100:.3f}%/8h** ({lect}){oi_s} · sesgo **{sesgo}**.{dv_s}"


# ───────────────────────── CONFLUENCIA ─────────────────────────
def _confluencia_md(snap) -> str:
    z = _b(snap, "confluencia").get("zonas"); precio = _precio(snap)
    if not z or not isinstance(precio, (int, float)):
        return ""
    tabla = confluencia.tabla_md(z, precio)
    if not tabla:
        return ""
    return ("## 🎯 Confluencia S/R + EMAs (multi-TF)\n\n" + tabla +
            "\n\n> ● = fuerza (cada TF una vez · W×3·D×2·4H×1). 🔴 resistencia / 🟢 soporte. "
            "Una zona vale más cuantos más TF la marcan. Mismas zonas dibujadas en la ficha.\n")


def _confluencia_tg(snap) -> str:
    z = _b(snap, "confluencia").get("zonas"); precio = _precio(snap)
    if not z or not isinstance(precio, (int, float)):
        return ""
    t = confluencia.top_zonas(z, precio)
    return f"🎯 Confluencia: {t}\n" if t else ""


# ───────────────────────── COMPRAS SPOT (Fib real) ─────────────────────────
def _compras_spot(snap) -> str:
    sp = _b(snap, "spot")
    fib = sp.get("fib") if sp else None
    if not fib:
        return ""
    lo, hi = sp.get("swing_low"), sp.get("swing_high")
    reparto = {0.382: 20, 0.5: 30, 0.618: 30, 0.786: 20}
    filas, medio_num, medio_den = "", 0.0, 0.0
    for r in (0.382, 0.5, 0.618, 0.786):
        p = fib.get(str(r)) or fib.get(r)
        if not isinstance(p, (int, float)):
            continue
        w = reparto[r]
        medio_num += p * w; medio_den += w
        filas += f"| 🟢 Fib {r} | {_dolar(p)} | {w}% |\n"
    medio = medio_num / medio_den if medio_den else None
    return (
        "## 🟢 Compras Spot — acumulación de ciclo\n\n"
        f"Mapa **Fibonacci** del último impulso ({_dolar(lo)} → {_dolar(hi)}). Las ondas (Elliott) y el "
        "ajuste fino son **manuales** (tuyos); la máquina da las zonas y la escalera DCA.\n\n"
        "| Zona (Fib) | Precio | % liquidez |\n|---|---|---|\n" + filas +
        (f"\n> **Precio medio acumulando por tramos ≈ {_dolar(medio)}.** " if medio else "\n> ") +
        "No perseguir · reservar liquidez · realizar por tramos. Cero prisa.\n"
    )


def _spot_tg(snap) -> str:
    sp = _b(snap, "spot"); fib = sp.get("fib") if sp else None
    if not fib:
        return ""
    z = [fib.get(str(r)) or fib.get(r) for r in (0.382, 0.5, 0.618)]
    z = [p for p in z if isinstance(p, (int, float))]
    return ("🟢 Spot DCA: " + " / ".join(_dolar(p) for p in z) + "\n") if z else ""


# ───────────────────────── NIVELES REF ─────────────────────────
def _niveles_md(snap) -> str:
    nr = load_config().get("niveles_ref", {})
    fic = _b(snap, "ficha"); filas = []
    if fic.get("nivel_clave"):
        nc = fic["nivel_clave"]
        filas.append(f"| **Nivel clave (ficha)** | {_dolar(nc.get('precio'))} | {'●'*nc.get('score',0)}{'○'*(5-nc.get('score',0))} |")
    for k, lab in {"open_anual": "Open anual", "breakeven_etf": "Breakeven ETF",
                   "sma365": "SMA365 (umbral expansión)", "coste_sth": "Coste STH (invalidación)",
                   "coste_lth": "Coste LTH (suelo holders)"}.items():
        if nr.get(k):
            filas.append(f"| {lab} | {_dolar(nr[k])} | |")
    return ("| Nivel | Precio | |\n|---|---|---|\n" + "\n".join(filas)) if filas else ""


# ───────────────────────── DIRECTRIZ (adaptada) ─────────────────────────
def _directriz(snap) -> str:
    estado, n = _estado(snap)
    if estado == "EXPANSIÓN":
        return ("**Fondo alcista confirmado** (6/6). Constructivos en el ciclo, pero **sin perseguir**: "
                "ampliar solo por tramos en soporte. Cero apalancamiento.")
    if estado == "CONTRACCIÓN":
        return (f"**El régimen NO acompaña** ({n}/6): fondo frío. **Defensivos** — preservar liquidez, nada de "
                "perseguir; solo acumulación spot por tramos en soportes fuertes. Cero apalancamiento.")
    return (f"**Transición** ({n}/6): ni expansión ni suelo claro. Prudencia y esperar confirmación. "
            "Cero apalancamiento.")


def _que_es_regimen(estado) -> str:
    return ("El **régimen** mide el FONDO (no el momento): **EXPANSIÓN** = las 6 condiciones cumplidas "
            "(+3 días de confirmación) = ciclo alcista confirmado; **CONTRACCIÓN** = la mayoría incumplen "
            "= fondo débil; **TRANSICIÓN** = en medio.")


# ───────────────────────── PULSO 4H ─────────────────────────
def _pulso(snap) -> dict:
    m = _b(snap, "medias"); av = _b(snap, "avizor"); fic = _b(snap, "ficha")
    precio = _dolar(m.get("precio"))
    sx = f"{fic.get('sesgo',{}).get('x')}/4" if fic.get("sesgo") else "s/d"
    nc = fic.get("nivel_clave", {})
    pdf = f"""## ⚡ Pulso 4H

BTC **{precio}** · sesgo técnico de la ficha **{sx}** (cuántas señales alcistas de 4).

{_avizor_bloque(snap)}
{_confluencia_md(snap)}
## 🧭 Lectura
""" + "\n".join(f"- {b}" for b in _lectura_bullets(snap))
    tg = (f"⚡ **CARMON · Pulso 4H**\nBTC **{precio}** · sesgo {sx}.\n{_avizor_linea(av)}\n"
          f"{_confluencia_tg(snap)}Nivel clave: **{_dolar(nc.get('precio'))}**.")
    return {"pdf": pdf, "telegram": tg}


def _lectura_bullets(snap) -> list[str]:
    out = []
    estado, n = _estado(snap)
    out.append(f"Régimen **{estado}** ({n}/6) → {('fondo alcista' if estado=='EXPANSIÓN' else 'fondo débil' if estado=='CONTRACCIÓN' else 'sin sesgo claro de fondo')}.")
    av = _b(snap, "avizor")
    if av.get("funding_lectura") == "cargado":
        out.append("Funding cargado = apalancamiento tenso, ojo barrido.")
    dom = _b(snap, "dominancias")
    if dom.get("cuadrante"):
        out.append(f"Rotación: {dom['cuadrante']}.")
    out.append("Se opera con la estructura, no con la narrativa. Cero apalancamiento.")
    return out


# ───────────────────────── DIARIO ─────────────────────────
def _diario(snap) -> dict:
    m = _b(snap, "medias"); av = _b(snap, "avizor"); oc = _b(snap, "onchain")
    dom = _b(snap, "dominancias"); etf = _b(snap, "etf")
    estado, n = _estado(snap); precio = _dolar(m.get("precio"))
    pdf = f"""## 📊 Mercado

BTC **{precio}** · {'sobre' if (m.get('sma365_dist') or 0) >= 0 else 'bajo'} SMA365 ({_pct(m.get('sma365_dist'))}) · {'sobre' if (m.get('sma90_dist') or 0) >= 0 else 'bajo'} SMA90 ({_pct(m.get('sma90_dist'))}).
Dominancia BTC {dom.get('btc_d','s/d')}% · USDT {dom.get('usdt_d','s/d')}% · {dom.get('cuadrante','s/d')}.

> **Lectura:** régimen **{estado}** ({n}/6). {_que_es_regimen(estado)}

{_avizor_bloque(snap)}
## ⛓️ On-chain

LTH SOPR (7D): **{_r(oc.get('lth_sopr_7d'))}** · Coste STH **{_dolar(oc.get('coste_sth'))}** · Coste LTH **{_dolar(oc.get('coste_lth'))}**.

> **Lectura:** el **coste STH** es la invalidación (manos cortas en pérdidas si se pierde con fuerza); el **coste LTH** es el suelo de holders. SOPR<1 = los holders NO venden en pérdidas.

## ⚖️ Flujos ETF

Neto del día: **{_r(etf.get('neto_dia'), 1)}** M$ · 5 días: {_r(etf.get('neto_5d'), 1)} M$.

> **Lectura:** entradas = demanda institucional; salidas sostenidas = dinero cauto.

{_confluencia_md(snap)}
## 🎯 Niveles de referencia

{_niveles_md(snap)}

## 🧭 Directriz

{_directriz(snap)}"""
    tg = (f"☀️ **CARMON · Diario** · {estado} ({n}/6)\nBTC **{precio}**.\n{_avizor_linea(av)}\n"
          f"{_confluencia_tg(snap)}Cuadrante: {dom.get('cuadrante','s/d')}. Cero apalancamiento.")
    return {"pdf": pdf, "telegram": tg}


# ───────────────────────── SEMANAL ─────────────────────────
def _semanal(snap) -> dict:
    m = _b(snap, "medias"); oc = _b(snap, "onchain"); av = _b(snap, "avizor")
    inter = _b(snap, "intermercado"); etf = _b(snap, "etf")
    estado, n = _estado(snap); precio = _dolar(m.get("precio"))
    reg = _b(snap, "regimen")
    filas = ""
    for d in (reg.get("detalle") or {}).values():
        v = d.get("valor")
        vs = (f"{v:.4f}" if isinstance(v, (int, float)) else "s/d")
        filas += f"| {d.get('desc','')} | {vs} | {'✅' if d.get('cumple') else '❌'} |\n"
    corr = ""
    if inter.get("sp500_20d"):
        c = inter["sp500_20d"]; corr = f"Correlación BTC-S&P (20d): **{c.get('correlacion')}** ({c.get('lectura')})."
    sth = _dolar(oc.get("coste_sth"))
    pdf = f"""## 🎯 Las 3 preguntas del inversor

| Pregunta | Respuesta | El número que la sostiene |
|---|---|---|
| **¿Cómo me posiciono?** | {'Mantener ciclo, no ampliar de golpe' if estado=='EXPANSIÓN' else 'Prudencia, preservar liquidez'} | régimen {estado} ({n}/6) |
| **¿Qué hago si actúo?** | Solo por tramos, en soportes | coste STH {sth} |
| **¿Qué vigilo?** | Breakeven ETF arriba · coste STH como invalidación abajo | {sth} |

## 🧭 Régimen + las 6 condiciones

BTC **{precio}** · **{estado}** ({n}/6).

| Condición | Valor | |
|---|---|---|
{filas}
> **Lectura:** {_que_es_regimen(estado)}

{_avizor_bloque(snap)}
## ⛓️ On-chain de fondo

LTH SOPR (7D) {_r(oc.get('lth_sopr_7d'))} · Young MVRV {_r(oc.get('young_mvrv_7d'))} · Coste STH {sth} · Coste LTH {_dolar(oc.get('coste_lth'))}.

> **Lectura:** MVRV<1 y SOPR<1 = cohortes bajo coste medio y sin vender en pérdidas (frío, no caro). El **coste STH {sth}** es la bisagra entre corrección sana y deterioro.

## 🌐 Macro & intermercado

{corr or 'Intermercado: s/d.'}
Flujos ETF — neto 5 días: {_r(etf.get('neto_5d'), 1)} M$.

> **Lectura:** correlación alta con bolsa USA = si Wall Street corrige, BTC acompaña. ETF en salidas = sin viento de cola institucional.

{_confluencia_md(snap)}
## 🎯 Arquitectura de precios

{_niveles_md(snap)}

{_compras_spot(snap)}
## 🧭 Directriz

{_directriz(snap)}"""
    tg = (f"📅 **CARMON · Semanal** · {estado} ({n}/6)\nBTC **{precio}**.\n{_avizor_linea(av)}\n"
          f"{_confluencia_tg(snap)}{_spot_tg(snap)}"
          f"🎯 Coste STH {sth} (invalidación) · Coste LTH {_dolar(oc.get('coste_lth'))}.\n"
          f"🧭 {_directriz(snap).replace('**','')}")
    return {"pdf": pdf, "telegram": tg}


def redactar(snap: dict, tipo: str) -> dict:
    fn = {"pulso_4h": _pulso, "diario": _diario, "semanal": _semanal}.get(tipo, _diario)
    return fn(snap)
