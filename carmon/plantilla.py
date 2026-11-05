"""
Redactor LOCAL (modo gratis) — genera el texto del informe desde el snapshot con
PLANTILLAS, sin llamar a ninguna API. Mismos datos y disciplina (nunca inventa: lo
que falta va "s/d"), pero prosa fija en vez de redacción con LLM.

run.py usa este módulo cuando NO hay ANTHROPIC_API_KEY. Si algún día se añade la
clave, usa el redactor con Claude (voz completa) sin tocar nada más.
Devuelve {"pdf": markdown, "telegram": corto}.
"""
from __future__ import annotations

from . import load_config

PIE = "*Orienta, no ejecuta · describe lo que hay, no predice · no es asesoramiento financiero.*"


def _b(snap, nombre) -> dict:
    x = snap.get("bloques", {}).get(nombre, {})
    return x if isinstance(x, dict) and not (x.get("_error") or x.get("_pendiente")) else {}


def _dolar(v):
    return f"${v:,.0f}" if isinstance(v, (int, float)) else "s/d"


def _pct(v, signo=True):
    if not isinstance(v, (int, float)):
        return "s/d"
    return f"{v*100:+.2f}%" if signo else f"{v*100:.2f}%"


def _avizor_linea(av) -> str:
    f = av.get("funding")
    if not isinstance(f, (int, float)):
        return "Avizor: s/d."
    lect = av.get("funding_lectura", "—"); sesgo = av.get("sesgo", "—")
    signo = av.get("funding_signo", "largos pagan" if f > 0 else "cortos pagan")
    extra = " ⚠️ riesgo barrido" if lect == "cargado" else ""
    return f"Funding **{f*100:.3f}%/8h** ({lect}, {signo}){extra} · sesgo **{sesgo}**."


def _lectura_bullets(snap) -> list[str]:
    out = []
    reg = _b(snap, "regimen")
    if reg:
        out.append(f"Régimen **{reg.get('estado','s/d')}** ({reg.get('cumplidas','?')}/6).")
    av = _b(snap, "avizor")
    if av.get("funding_lectura") == "cargado":
        out.append("Funding cargado = apalancamiento tenso, ojo barrido.")
    dom = _b(snap, "dominancias")
    if dom.get("cuadrante"):
        out.append(f"Rotación: {dom['cuadrante']}.")
    out.append("Cero apalancamiento.")
    return out


def _niveles_md(snap) -> str:
    nr = load_config().get("niveles_ref", {})
    fic = _b(snap, "ficha")
    filas = []
    if fic.get("nivel_clave"):
        nc = fic["nivel_clave"]
        filas.append(f"| **Nivel clave (ficha)** | {_dolar(nc.get('precio'))} | {'●'*nc.get('score',0)}{'○'*(5-nc.get('score',0))} |")
    etiquetas = {"open_anual": "Open anual", "breakeven_etf": "Breakeven ETF",
                 "sma365": "SMA365 (umbral expansión)", "coste_sth": "Coste STH (invalidación)",
                 "coste_lth": "Coste LTH (suelo holders)"}
    for k, lab in etiquetas.items():
        if nr.get(k):
            filas.append(f"| {lab} | {_dolar(nr[k])} | |")
    if not filas:
        return ""
    return "| Nivel | Precio | |\n|---|---|---|\n" + "\n".join(filas)


# ───────────────────────── PULSO 4H ─────────────────────────
def _pulso(snap) -> dict:
    m = _b(snap, "medias"); av = _b(snap, "avizor"); fic = _b(snap, "ficha")
    precio = _dolar(m.get("precio"))
    sesgo_fic = fic.get("sesgo", {})
    sx = f"{sesgo_fic.get('x')}/4" if sesgo_fic else "s/d"
    nc = fic.get("nivel_clave", {})
    pdf = f"""## ⚡ Pulso

BTC **{precio}** · sesgo técnico **{sx}**.

## 💸 Derivados (avizor)

{_avizor_linea(av)}

## 🎯 Nivel más cercano

Nivel clave: **{_dolar(nc.get('precio'))}** {'●'*nc.get('score',0)+'○'*(5-nc.get('score',0)) if nc else 's/d'}.

## 🧭 Lectura
""" + "\n".join(f"- {b}" for b in _lectura_bullets(snap)) + f"\n\n{PIE}"
    tg = (f"⚡ **CARMON · Pulso 4H**\nBTC **{precio}** · sesgo {sx}.\n{_avizor_linea(av)}\n"
          f"Nivel clave: **{_dolar(nc.get('precio'))}**.\n{PIE}")
    return {"pdf": pdf, "telegram": tg}


# ───────────────────────── DIARIO ─────────────────────────
def _diario(snap) -> dict:
    m = _b(snap, "medias"); reg = _b(snap, "regimen"); av = _b(snap, "avizor")
    oc = _b(snap, "onchain"); dom = _b(snap, "dominancias"); etf = _b(snap, "etf")
    precio = _dolar(m.get("precio"))
    pdf = f"""## 📊 Mercado

BTC **{precio}** · sobre SMA365 {_pct(m.get('sma365_dist'))} · sobre SMA90 {_pct(m.get('sma90_dist'))}.
Dominancia BTC {dom.get('btc_d','s/d')}% · USDT {dom.get('usdt_d','s/d')}% · {dom.get('cuadrante','s/d')}.

## 💸 Derivados (avizor)

{_avizor_linea(av)}

## ⛓️ On-chain

LTH SOPR (7D): **{oc.get('lth_sopr_7d','s/d')}** · Coste STH **{_dolar(oc.get('coste_sth'))}** · Coste LTH **{_dolar(oc.get('coste_lth'))}**.

## ⚖️ Flujos ETF

Neto del día: **{etf.get('neto_dia','s/d')}** M$ · 5 días: {etf.get('neto_5d','s/d')} M$.

## 🎯 Niveles

{_niveles_md(snap)}

## 🧭 Lectura rápida
""" + "\n".join(f"- {b}" for b in _lectura_bullets(snap)) + f"\n\n{PIE}"
    tg = (f"☀️ **CARMON · Diario** · Régimen {reg.get('estado','s/d')} ({reg.get('cumplidas','?')}/6)\n"
          f"BTC **{precio}**.\n{_avizor_linea(av)}\n"
          f"Cuadrante: {dom.get('cuadrante','s/d')}.\nCero apalancamiento.\n{PIE}")
    return {"pdf": pdf, "telegram": tg}


# ───────────────────────── SEMANAL ─────────────────────────
def _semanal(snap) -> dict:
    m = _b(snap, "medias"); reg = _b(snap, "regimen"); oc = _b(snap, "onchain")
    av = _b(snap, "avizor"); inter = _b(snap, "intermercado"); etf = _b(snap, "etf")
    precio = _dolar(m.get("precio"))
    # scorecard 6 condiciones
    filas = ""
    for k, d in (reg.get("detalle") or {}).items():
        v = d.get("valor")
        vs = (f"{v:.4f}" if isinstance(v, (int, float)) else "s/d")
        filas += f"| {d.get('desc','')} | {vs} | {'✅' if d.get('cumple') else '❌'} |\n"
    corr = ""
    if inter.get("sp500_20d"):
        c = inter["sp500_20d"]; corr = f"Correlación BTC-S&P (20d): **{c.get('correlacion')}** ({c.get('lectura')})."
    pdf = f"""## 🎯 Las 3 preguntas

- **¿Cómo me posiciono?** Régimen {reg.get('estado','s/d')} ({reg.get('cumplidas','?')}/6) manda el fondo.
- **¿Qué hago si actúo?** Por tramos, en soportes (coste STH {_dolar(oc.get('coste_sth'))}).
- **¿Qué vigilo?** Breakeven ETF y coste STH como invalidación.

## 🧭 Régimen + las 6 condiciones

BTC **{precio}** · **{reg.get('estado','s/d')}** ({reg.get('cumplidas','?')}/6).

| Condición | Valor | |
|---|---|---|
{filas}
## 💸 Derivados (avizor)

{_avizor_linea(av)}

## ⛓️ On-chain de fondo

LTH SOPR (7D) {oc.get('lth_sopr_7d','s/d')} · Young MVRV {oc.get('young_mvrv_7d','s/d')} · Coste STH {_dolar(oc.get('coste_sth'))} · Coste LTH {_dolar(oc.get('coste_lth'))}.

## 🌐 Macro & intermercado

{corr or 'Intermercado: s/d.'}
Flujos ETF — neto 5 días: {etf.get('neto_5d','s/d')} M$.

## 🎯 Arquitectura de precios

{_niveles_md(snap)}

## 🧭 Directriz

Constructivos en el ciclo, defensivos en lo táctico. Cero apalancamiento. Se opera con la estructura, no con la narrativa.

{PIE}"""
    tg = (f"📅 **CARMON · Semanal** · {reg.get('estado','s/d')} ({reg.get('cumplidas','?')}/6)\n"
          f"BTC **{precio}**.\n"
          f"🎯 Coste STH {_dolar(oc.get('coste_sth'))} (invalidación) · Coste LTH {_dolar(oc.get('coste_lth'))}.\n"
          f"🧭 Constructivos en el ciclo, defensivos en lo táctico. Cero apalancamiento.\n{PIE}")
    return {"pdf": pdf, "telegram": tg}


def redactar(snap: dict, tipo: str) -> dict:
    fn = {"pulso_4h": _pulso, "diario": _diario, "semanal": _semanal}.get(tipo, _diario)
    return fn(snap)
