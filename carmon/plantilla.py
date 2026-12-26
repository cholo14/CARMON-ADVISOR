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
from .cache import leer, escribir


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


def _dom(v):
    """Dominancia a 1 decimal (acepta número o cadena); 's/d' si no es numérico."""
    try:
        return f"{float(v):.1f}"
    except (TypeError, ValueError):
        return "s/d"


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
    base = (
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
    # ATAS (Binance, 1 exchange) + piezas Molina de derivados (L/S, opciones)
    extra = _atas_md(snap) + _lsr_md(snap) + _opciones_md(snap)
    return base + extra


def _avizor_linea(av) -> str:
    f = av.get("funding")
    if not isinstance(f, (int, float)):
        return "Avizor: s/d."
    lect = av.get("funding_lectura", "—"); sesgo = av.get("sesgo", "—")
    oi = av.get("oi_chg_24h")
    oi_s = f" · OI {oi*100:+.1f}%" if isinstance(oi, (int, float)) else ""
    dv = av.get("cvd_divergencia")
    dv_s = f"\n{dv}" if dv and dv != "s/d" else ""
    lsr = av.get("lsr")
    ls_s = f" · L/S {_r(lsr, 1)}" if isinstance(lsr, (int, float)) else ""
    return f"💸 Funding **{f*100:.3f}%/8h** ({lect}){oi_s} · sesgo **{sesgo}**{ls_s}.{dv_s}"


# ───────────────── ATAS (Binance) — complemento del avizor ─────────────────
def _atas_md(snap) -> str:
    at = _b(snap, "atas")
    if not at or at.get("_pendiente") or not at.get("estado"):
        return ""
    return f"> └ **ATAS (Binance):** {at.get('veredicto')}\n"


def _atas_tg(snap) -> str:
    at = _b(snap, "atas")
    if not at or at.get("_pendiente") or not at.get("estado"):
        return ""
    ico = {"coinciden": "✅", "divergen": "⚠️"}.get(at.get("estado"), "•")
    return f"🅰️ **ATAS (Binance):** {at.get('veredicto')} {ico}"


# ───────── TÉCNICO MULTI-TF (MAGO · Bitman, sin capturas) ─────────
_KONC_ETIQ = {"compra": "🟢 entrada", "cruce_aviso": "🟢 setup", "venta": "🔴 salida",
              "salida_aviso": "🟠 ojo", "bajista_fuerte": "🔴 bajista",
              "debil": "🟠 débil", "neutral": "⚪ neutral"}
_TF_ORDEN = ["1H", "4H", "1D", "1S", "2S", "1M"]


def _konc_celda(k) -> str:
    if not k or k.get("_error") or not k.get("estado"):
        return "s/d"
    return _KONC_ETIQ.get(k.get("estado"), k.get("estado"))


def _tf_dot(v) -> str:
    k = (v.get("koncorde") or {}).get("estado")
    if k in ("compra", "cruce_aviso"):
        return "🟢"
    if k in ("venta", "bajista_fuerte"):
        return "🔴"
    return "🟢" if v.get("ao_sobre0") else "🟠"


def _tecnico_mtf_md(snap) -> str:
    mtf = _b(snap, "tecnico_mtf")
    if not mtf:
        return ""
    filas = []
    for tf in _TF_ORDEN:
        v = mtf.get(tf)
        if not v or v.get("_pendiente"):
            filas.append(f"| **{tf}** | s/d | s/d | s/d | s/d | s/d | s/d | s/d |")
            continue
        ema = "↑" if v.get("precio_vs_ema50") == "sobre" else "↓"
        ao = f"{_r(v.get('ao'), 0)} {'🟩' if v.get('ao_color') == 'verde' else '🟥'}"
        sqz = f"{_r(v.get('sqz'), 0)} {'🟩' if v.get('sqz_color') == 'verde' else '🟥'}"
        sqz += "·ON" if v.get("squeeze") == "ON" else ""
        bbwp = v.get("bbwp"); bbwp = f"{bbwp:.0f}" if isinstance(bbwp, (int, float)) else "s/d"
        ml = (v.get("ml_rsi") or {}).get("estado", "s/d")
        filas.append(f"| **{tf}** | {ema} | {ao} | {_r(v.get('adx'), 0)} | {sqz} | "
                     f"{bbwp} | {ml} | {_konc_celda(v.get('koncorde'))} |")
    if not filas:
        return ""
    return ("## 📐 Técnico multi-TF (MAGO · Bitman)\n\n"
            "_Calculado por el bot (sin capturas): AO, ADX, SQZ, BBWP, ML RSI + Koncorde._\n\n"
            "| TF | vsEMA50 | AO | ADX | SQZ | BBWP | ML RSI | Koncorde |\n"
            "|---|---|---|---|---|---|---|---|\n" + "\n".join(filas) + "\n")


def _tecnico_mtf_tg(snap) -> str:
    mtf = _b(snap, "tecnico_mtf")
    if not mtf:
        return ""
    partes = []
    for tf in _TF_ORDEN:
        v = mtf.get(tf)
        if v and not v.get("_pendiente"):
            partes.append(f"{tf}{_tf_dot(v)}")
    return "📐 **MTF:** " + " ".join(partes) if partes else ""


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


# ───────────────────────── COMPRA SPOT (Koncorde) ─────────────────────────
def _koncorde_spot(snap, bloque: str = "koncorde", tf: str = "diaria") -> str:
    k = _b(snap, bloque)
    if not k or not isinstance(k.get("media"), (int, float)):
        return ""
    estado = k.get("estado", "neutral")
    form = f" *(vela {tf} en formación — se confirma al cierre)*" if k.get("en_formacion") else ""
    verdes = k.get("ao_barras_verdes"); rojas = k.get("ao_barras_rojas"); umbral = k.get("ao_barras_umbral")
    aviso_cruce = "⚠️ **Cruce HOY** (verde sobre la media). " if k.get("cruce_hoy") else ""
    if estado == "compra":
        señal = (f"🟢 **ENTRADA / COMPRA SPOT** — la verde cruza por encima de la media (sobre 0) **+ gatillo AO** "
                 f"({'AO>0' if k.get('ao_alcista') else f'{verdes} barras verdes acercándose a 0'}).")
    elif estado == "cruce_aviso":
        señal = (f"{aviso_cruce}🟠 Setup armado (verde sobre la media) — **esperando gatillo AO**: "
                 f"AO>0, o <0 con ≥{umbral} barras verdes seguidas (lleva {verdes}).")
    elif estado == "venta":
        señal = (f"🔴 **SALIDA / VENTA** — la verde cae por debajo de la media **+ AO en descenso** "
                 f"({'AO<0' if not k.get('ao_alcista') else f'{rojas} barras rojas seguidas'}). Reducir/realizar.")
    elif estado == "salida_aviso":
        señal = ("🟠 La verde **cae por debajo de la media** — vigilar salida; el AO todavía no desciende con claridad.")
    elif estado == "bajista_fuerte":
        señal = "🔴 **BAJISTA FUERTE** — la montaña se ha hundido por debajo de 0."
    elif estado == "debil":
        señal = "🟠 Débil — la montaña está por debajo de 0; sin setup."
    else:
        señal = "⚪ Neutral — la media no está sobre la montaña; esperar cruce."
    ao = k.get("ao")
    ao_txt = (f"{_r(ao, 0)} ({'alcista' if k.get('ao_alcista') else 'bajista'}, "
              f"{verdes}🟩 / {rojas}🟥 seguidas)" if isinstance(ao, (int, float)) else "s/d")
    titulo = "Compra/Venta Spot (Koncorde)" if tf != "diaria" else "Compra Spot (Koncorde)"
    return (
        f"## 🟢 {titulo}\n\n"
        "**Entrada:** la **verde (montaña) cruza por encima de la media** (línea), sobre 0 (*aviso*) **+ gatillo AO** "
        "(AO>0, o <0 con varias barras verdes acercándose a 0). "
        "**Salida:** la verde cae por debajo de la media **+ AO en descenso**. Montaña bajo 0 = bajista fuerte.\n\n"
        "| Koncorde | Valor |\n|---|---|\n"
        f"| Montaña ({k.get('montana_col','verde')}) | {_r(k.get('montana'), 2)} |\n"
        f"| Media (línea verde) | {_r(k.get('media'), 2)} |\n"
        f"| Manos fuertes (azul) | {_r(k.get('azul'), 2)} |\n"
        f"| AO (gatillo) | {ao_txt} |\n"
        f"\n> {señal}{form}\n"
    )


def _koncorde_tg(snap, bloque: str = "koncorde") -> str:
    k = _b(snap, bloque)
    if not k or not k.get("estado"):
        return ""
    e = k.get("estado")
    if e == "compra":
        return "🟢 Koncorde: **ENTRADA SPOT** (cruce media/montaña + gatillo AO).\n"
    if e == "venta":
        return "🔴 Koncorde: **SALIDA** (media sale de la montaña + AO en descenso).\n"
    if k.get("cruce_hoy"):
        return "⚠️ Koncorde: **cruce media/montaña HOY** — setup armado, esperando gatillo AO.\n"
    if e == "bajista_fuerte":
        return "🔴 Koncorde: montaña bajo 0 (bajista fuerte).\n"
    return ""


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


def _mtf_voto(snap) -> str:
    mtf = _b(snap, "tecnico_mtf")
    if not mtf:
        return "n"
    g = r = 0
    for tf in _TF_ORDEN:
        v = mtf.get(tf)
        if not v or v.get("_pendiente"):
            continue
        d = _tf_dot(v)
        if d == "🟢":
            g += 1
        elif d == "🔴":
            r += 1
    return "a" if g > r else "b" if r > g else "n"


def _votos(snap):
    """Confluencia ponderada de capas para la tesis. Cada capa vota a/b/n."""
    reg, _ = _estado(snap)
    regv = "a" if reg == "EXPANSIÓN" else "b" if reg == "CONTRACCIÓN" else "n"
    av = _b(snap, "avizor"); s = (av.get("sesgo") or "").lower()
    avz = "a" if "alc" in s else "b" if "baj" in s else "n"
    cfg = load_config().get("niveles_ref", {}); precio = _precio(snap)
    sth, lth = cfg.get("coste_sth"), cfg.get("coste_lth")
    oc = ("a" if precio >= sth else "n" if precio >= lth else "b") if (isinstance(precio, (int, float)) and sth and lth) else "n"
    e = _b(snap, "etf").get("neto_5d")
    mac = "a" if isinstance(e, (int, float)) and e > 0 else "b" if isinstance(e, (int, float)) and e < 0 else "n"
    konc = _b(snap, "koncorde").get("estado")
    kv = "a" if konc in ("compra", "cruce_aviso") else "b" if konc in ("venta", "bajista_fuerte") else "n"
    votos = [("Régimen", regv), ("Técnico MTF", _mtf_voto(snap)), ("Avizor", avz),
             ("On-chain", oc), ("Macro", mac), ("Koncorde", kv)]
    na = sum(1 for _, v in votos if v == "a"); nb = sum(1 for _, v in votos if v == "b")
    sesgo = "alcista" if na > nb else "bajista" if nb > na else "mixto"
    return votos, sesgo, na, nb


def _zonas_sr(snap):
    z = _b(snap, "confluencia").get("zonas"); precio = _precio(snap)
    if not z or not isinstance(precio, (int, float)):
        return None
    res = [x for x in z if x.get("rol") == "R"]
    sop = [x for x in z if x.get("rol") == "S"]
    return {
        "precio": precio,
        "res_cerca": min(res, key=lambda x: x["precio"]) if res else None,
        "sop_cerca": max(sop, key=lambda x: x["precio"]) if sop else None,
        "res_fuerte": max(res, key=lambda x: x["fuerza"]) if res else None,
        "sop_fuerte": max(sop, key=lambda x: x["fuerza"]) if sop else None,
    }


def _liq_nota() -> str:
    # Liquidaciones = confluencia OPCIONAL (principio Carlos): suma, nunca invalida.
    return ("> ➕ *Liquidaciones (opcional): añadir el mapa de niveles afina el objetivo; "
            "su ausencia no invalida la tesis.*")


def _escenarios_md(snap) -> str:
    votos, sesgo, na, nb = _votos(snap)
    sr = _zonas_sr(snap)
    cap = " · ".join(f"{c} {'🟢' if v == 'a' else '🔴' if v == 'b' else '🟠'}" for c, v in votos)
    enc = f"Confluencia: {cap} → **sesgo {sesgo}** ({na}🟢/{nb}🔴).\n\n"
    if not sr:
        return (f"## 🧠 Tesis & escenarios\n\n{enc}"
                f"Sin zonas S/R suficientes para objetivos concretos.\n\n{_liq_nota()}\n")

    def lv(z):
        return _dolar(z["precio"]) if z else "s/d"
    rc, sc = sr["res_cerca"], sr["sop_cerca"]
    if sesgo == "alcista":
        A = f"**A · Principal (alcista):** aguantar sobre {lv(sc)} y **superar {lv(rc)}** → objetivo {lv(sr['res_fuerte'])}."
        B = f"**B · Alternativo:** rechazo en {lv(rc)} → corrección a {lv(sc)} (zona de compra)."
        C = f"**C · Invalidación:** perder {lv(sr['sop_fuerte'])} con fuerza → tesis alcista anulada."
    elif sesgo == "bajista":
        A = f"**A · Principal (bajista):** perder {lv(sc)} → objetivo {lv(sr['sop_fuerte'])}."
        B = f"**B · Alternativo:** defensa de {lv(sc)} → rebote a {lv(rc)} (sin cambio de fondo)."
        C = f"**C · Invalidación:** recuperar {lv(sr['res_fuerte'])} con fuerza → tesis bajista anulada."
    else:
        A = f"**A · Rango:** entre {lv(sc)} (soporte) y {lv(rc)} (resistencia); operar extremos."
        B = f"**B · Ruptura alcista:** sobre {lv(rc)} → {lv(sr['res_fuerte'])}."
        C = f"**C · Ruptura bajista:** bajo {lv(sc)} → {lv(sr['sop_fuerte'])}."
    return ("## 🧠 Tesis & escenarios\n\n" + enc +
            f"{A}\n\n{B}\n\n{C}\n\n{_liq_nota()}\n")


def _plan_md(snap) -> str:
    _, sesgo, _, _ = _votos(snap)
    sr = _zonas_sr(snap)

    def lv(z):
        return _dolar(z["precio"]) if z else "s/d"
    base = _directriz(snap)
    if sr and sesgo == "alcista":
        extra = f"Acumular por tramos en {lv(sr['sop_cerca'])}; invalidación {lv(sr['sop_fuerte'])}. No perseguir sobre {lv(sr['res_cerca'])}."
    elif sr and sesgo == "bajista":
        extra = f"Preservar liquidez; solo DCA spot en soportes fuertes ({lv(sr['sop_fuerte'])}). Nada de cuchillos."
    elif sr:
        extra = f"Operar el rango {lv(sr['sop_cerca'])}–{lv(sr['res_cerca'])}; esperar ruptura confirmada."
    else:
        extra = "Esperar confirmación de estructura."
    return f"## 🧭 Plan\n\n{base}\n\n{extra}\n\n> Cero apalancamiento.\n"


def _que_es_regimen(estado) -> str:
    return ("El **régimen** mide el FONDO (no el momento): **EXPANSIÓN** = las 6 condiciones cumplidas "
            "(+3 días de confirmación) = ciclo alcista confirmado; **CONTRACCIÓN** = la mayoría incumplen "
            "= fondo débil; **TRANSICIÓN** = en medio.")


# ───────────────── BLOQUES NUEVOS (Telegram): Qué hago · Qué cambió · Capas ─────
def _que_hago(snap) -> str:
    """Titular accionable, derivado del régimen."""
    estado, _ = _estado(snap)
    return {"EXPANSIÓN": "🟢 Acumular en soporte, no perseguir",
            "CONTRACCIÓN": "🔴 Defensivos — preservar liquidez, nada de perseguir"}.get(
                estado, "🟠 Prudencia, esperar confirmación")


def _capas_tg(snap) -> str:
    """Semáforo de coherencia entre capas: técnico · avizor · on-chain · macro."""
    fic = _b(snap, "ficha"); av = _b(snap, "avizor"); etf = _b(snap, "etf"); m = _b(snap, "medias")
    precio = m.get("precio"); cfg = load_config().get("niveles_ref", {})
    dot = {"a": "🟢", "b": "🔴", "n": "🟠"}
    x = fic.get("sesgo", {}).get("x") if fic.get("sesgo") else None
    tec = "a" if isinstance(x, int) and x >= 3 else "b" if isinstance(x, int) and x <= 1 else "n"
    s = (av.get("sesgo") or "").lower()
    avz = "a" if "alc" in s else "b" if "baj" in s else "n"
    sth, lth = cfg.get("coste_sth"), cfg.get("coste_lth")
    oc = ("a" if precio >= sth else "n" if precio >= lth else "b") if (isinstance(precio, (int, float)) and sth and lth) else "n"
    e = etf.get("neto_5d")
    mac = "a" if isinstance(e, (int, float)) and e > 0 else "b" if isinstance(e, (int, float)) and e < 0 else "n"
    estados = [tec, avz, oc, mac]
    na, nb = estados.count("a"), estados.count("b")
    overall = "mayoría alcista" if na > nb else "mayoría bajista" if nb > na else "dividido"
    return (f"📊 **Capas:** técnico {dot[tec]} / avizor {dot[avz]} / on-chain {dot[oc]} / "
            f"macro {dot[mac]} → **{overall}**")


def _cambios_tg(snap, tipo) -> str:
    """Delta vs el informe anterior del mismo tipo (guardado en caché)."""
    cfg = load_config().get("niveles_ref", {})
    m = _b(snap, "medias"); reg = _b(snap, "regimen"); av = _b(snap, "avizor")
    etf = _b(snap, "etf"); konc = _b(snap, "koncorde")
    precio = m.get("precio")
    e5 = etf.get("neto_5d")
    actual = {"precio": precio, "regimen": reg.get("estado"), "sesgo_avizor": av.get("sesgo"),
              "funding_lectura": av.get("funding_lectura"), "koncorde": konc.get("estado"),
              "etf5": (1 if isinstance(e5, (int, float)) and e5 > 0 else -1 if isinstance(e5, (int, float)) and e5 < 0 else 0)}
    ent = leer(f"prev_informe_{tipo}")
    prev = ent.get("data") if ent else None
    escribir(f"prev_informe_{tipo}", actual)
    if not prev:
        return ""
    ch = []
    if prev.get("regimen") and actual["regimen"] and prev["regimen"] != actual["regimen"]:
        ch.append(f"régimen {prev['regimen']}→{actual['regimen']}")
    if prev.get("sesgo_avizor") and actual["sesgo_avizor"] and prev["sesgo_avizor"] != actual["sesgo_avizor"]:
        ch.append(f"sesgo avizor {prev['sesgo_avizor']}→{actual['sesgo_avizor']}")
    if actual["funding_lectura"] and prev.get("funding_lectura") != actual["funding_lectura"]:
        ch.append(f"funding {actual['funding_lectura']}")
    if isinstance(prev.get("precio"), (int, float)) and isinstance(precio, (int, float)):
        for k, lab in [("coste_lth", "coste LTH"), ("coste_sth", "coste STH"), ("sma365", "SMA365"),
                       ("breakeven_etf", "breakeven ETF"), ("open_anual", "open anual")]:
            niv = cfg.get(k)
            if not niv:
                continue
            if prev["precio"] >= niv > precio:
                ch.append(f"perforado {lab} {_dolar(niv)}")
            elif prev["precio"] < niv <= precio:
                ch.append(f"recuperado {lab} {_dolar(niv)}")
    if prev.get("etf5") != actual["etf5"]:
        ch.append("ETF a entradas" if actual["etf5"] > 0 else "ETF a salidas" if actual["etf5"] < 0 else "")
    if actual["koncorde"] in ("compra", "venta") and prev.get("koncorde") != actual["koncorde"]:
        ch.append(f"Koncorde: {actual['koncorde']}")
    ch = [c for c in ch if c]
    return "🔀 **Cambió:** " + " · ".join(ch[:3]) if ch else "🔀 **Cambió:** sin cambios relevantes"


def _niveles_dist_tg(snap) -> str:
    """Soporte/resistencia más cercanos con distancia %."""
    z = _b(snap, "confluencia").get("zonas"); precio = _precio(snap)
    if not z or not isinstance(precio, (int, float)):
        return ""
    res = [x for x in z if x.get("rol") == "R"]; sop = [x for x in z if x.get("rol") == "S"]
    partes = []
    if sop:
        sx = max(sop, key=lambda x: x["precio"]); partes.append(f"soporte **{_dolar(sx['precio'])} ({(sx['precio']/precio-1)*100:+.1f}%)**")
    if res:
        rx = min(res, key=lambda x: x["precio"]); partes.append(f"resistencia **{_dolar(rx['precio'])} ({(rx['precio']/precio-1)*100:+.1f}%)**")
    return "🎯 " + " · ".join(partes) if partes else ""


def _onchain_tg(snap) -> str:
    oc = _b(snap, "onchain"); se = _b(snap, "sentimiento")
    s = f"⛓️ Coste STH {_dolar(oc.get('coste_sth'))} · LTH {_dolar(oc.get('coste_lth'))} · SOPR {_r(oc.get('lth_sopr_7d'))}"
    mv = oc.get("young_mvrv_7d")
    if isinstance(mv, (int, float)):
        s += f" · MVRV {_r(mv, 2)}"
    if isinstance(oc.get("sth_pl_ratio"), (int, float)):
        s += f" · STH P/L {_r(oc['sth_pl_ratio'], 2)}"
    if isinstance(se.get("fng"), (int, float)):
        s += f" · F&G {se['fng']}"
    return s


def _sth_pl_frag(snap) -> str:
    r = _b(snap, "onchain").get("sth_pl_ratio")
    return f" · STH benef/pérdida **{_r(r, 2)}**" if isinstance(r, (int, float)) else ""


def _macro_tg(snap) -> str:
    inter = _b(snap, "intermercado"); etf = _b(snap, "etf"); partes = []
    c = inter.get("sp500_20d")
    if c and isinstance(c.get("correlacion"), (int, float)):
        partes.append(f"corr S&P {c['correlacion']:.2f}")
    e = etf.get("neto_5d")
    if isinstance(e, (int, float)):
        partes.append(f"ETF 5d {e:+.0f}M")
    sc7 = _b(snap, "stablecoins").get("chg_7d")
    if isinstance(sc7, (int, float)):
        partes.append(f"stables 7d {sc7 * 100:+.1f}%")
    ob = inter.get("oro_btc") or {}
    if isinstance(ob.get("tend"), str):
        partes.append(f"reloj oro/BTC {ob.get('tend')}")
    return "🌐 " + " · ".join(partes) if partes else ""


def _flujos_tg(snap) -> str:
    """Línea compacta de demanda real: ETF spot + oferta de stablecoins."""
    etf = _b(snap, "etf"); sc = _b(snap, "stablecoins"); partes = []
    nd, n5 = etf.get("neto_dia"), etf.get("neto_5d")
    et = []
    if isinstance(nd, (int, float)):
        et.append(f"hoy {nd:+.0f}M")
    if isinstance(n5, (int, float)):
        et.append(f"5d {n5:+.0f}M")
    if et:
        partes.append("ETF " + " · ".join(et))
    sc7 = sc.get("chg_7d")
    if isinstance(sc7, (int, float)):
        partes.append(f"stables 7d {sc7 * 100:+.1f}%")
    return "💵 **Flujos:** " + " · ".join(partes) if partes else ""


def _ciclo_resumen(c) -> str:
    """Frase resumen del ciclo on-chain spot (síntesis de MVRV-Z, Puell y mineros)."""
    z, p, hr = c.get("mvrv_z"), c.get("puell"), c.get("hashribbon")
    suelo = techo = 0
    if isinstance(z, (int, float)):
        suelo += z < 0
        techo += z >= 5
    if isinstance(p, (int, float)):
        suelo += p < 0.5
        techo += p >= 4
    suelo += hr == "capitulación"
    if suelo >= 2:
        return "fondo de ciclo frío — zona histórica de acumulación"
    if techo >= 2:
        return "ciclo recalentado — zona de distribución/techo"
    if suelo and not techo:
        return "fondo tibio — sesgo a acumulación"
    if techo and not suelo:
        return "ciclo caliente — prudencia"
    return "ciclo en zona media"


def _ciclo_spot_tg(snap) -> str:
    """Línea de ciclo on-chain spot para Telegram: MVRV-Z, Puell, hash ribbons + resumen."""
    c = _b(snap, "onchain").get("ciclo_spot") or {}
    if not c:
        return ""
    partes = []
    if isinstance(c.get("mvrv_z"), (int, float)):
        partes.append(f"MVRV-Z {c['mvrv_z']:.1f}")
    if isinstance(c.get("puell"), (int, float)):
        partes.append(f"Puell {c['puell']:.2f}")
    if c.get("hashribbon"):
        partes.append(f"mineros {c['hashribbon']}")
    if not partes:
        return ""
    return (f"🔄 **Ciclo (spot):** {' · '.join(partes)} → {_ciclo_resumen(c)}. "
            f"_Fondo, no momento._")


def _ciclo_spot_md(snap) -> str:
    """Bloque de ciclo on-chain spot para el PDF."""
    c = _b(snap, "onchain").get("ciclo_spot") or {}
    if not c:
        return ""
    filas = []
    if isinstance(c.get("mvrv_z"), (int, float)):
        filas.append(f"MVRV-Z **{_r(c['mvrv_z'], 2)}** ({c.get('mvrv_z_lectura')})")
    if isinstance(c.get("puell"), (int, float)):
        filas.append(f"Puell **{_r(c['puell'], 2)}** ({c.get('puell_lectura')})")
    if c.get("hashribbon"):
        filas.append(f"mineros **{c['hashribbon']}** ({c.get('hashribbon_lectura')})")
    if not filas:
        return ""
    return "\n\n**Ciclo (spot):** " + " · ".join(filas) + ". _Señales de fondo (ciclo), no de momento._"


def _stables_md(snap) -> str:
    """Línea de oferta de stablecoins para el PDF (bloque de flujos)."""
    sc = _b(snap, "stablecoins")
    if not sc or sc.get("_error") or not isinstance(sc.get("total"), (int, float)):
        return ""

    def _p(x):
        return f"{x * 100:+.1f}%" if isinstance(x, (int, float)) else "s/d"

    tot = sc["total"] / 1e9
    lect = sc.get("lectura") or ""
    extra = f" {lect}." if lect else ""
    return (f"\n\nOferta stablecoins (USDT+USDC): **${tot:,.1f} B** · "
            f"7d {_p(sc.get('chg_7d'))} · 30d {_p(sc.get('chg_30d'))}.{extra}")


def _calendario_tg(snap) -> str:
    cal = _b(snap, "calendario")
    prox = (cal.get("proximos") or []) if cal else []
    altos = [e for e in prox if e.get("impacto") == "alto"][:3]
    if not altos:
        return ""
    return "📅 **Próximo macro:** " + " · ".join(f"{e['evento']} (en {e['en']}d)" for e in altos)


def _calendario_md(snap) -> str:
    cal = _b(snap, "calendario")
    if not cal or not cal.get("proximos"):
        return ""
    filas = ""
    for e in cal["proximos"][:6]:
        ic = "🔴" if e["impacto"] == "alto" else "🟠"
        filas += f"| en {e['en']}d | {e['evento']} | {ic} {e['impacto']} | {e['tipo']} |\n"
    out = ("## 📅 Calendario — próximos catalizadores\n\n"
           "| Cuándo | Evento | Impacto | Tipo |\n|---|---|---|---|\n" + filas)
    alto = next((e for e in cal["proximos"] if e.get("impacto") == "alto"), None)
    if alto and alto.get("reaccion"):
        out += f"\n> **Ojo con {alto['evento']} (en {alto['en']}d):** {alto['reaccion']}\n"
    return out


def _unir(*lineas) -> str:
    return "\n".join(l for l in lineas if l)


def _cabecera_md(snap, cambios, titular) -> str:
    """Cabecera accionable del PDF (espeja el Telegram): Qué hago · Qué cambió · Capas."""
    return _unir(f"🧭 **{titular}:** {_que_hago(snap)}", cambios, _capas_tg(snap))


# ──── MOLINA DISUELTO: cada pieza en su capa natural, etiqueta "(Molina)" ────
# La caja Molina desaparece. Opciones + L/S → AVIZOR (derivados);
# Reloj oro/BTC → INTERMERCADO; MVRV + F&G → ON-CHAIN; síntesis ciclo&flujo abajo.
def _dot(sesgo) -> str:
    return {"alcista": "🟢", "bajista": "🔴"}.get(sesgo, "🟠")


def _opciones_md(snap) -> str:
    opc = _b(snap, "opciones")
    if not isinstance(opc.get("max_pain"), (int, float)):
        return ""
    pc = opc.get("pc_ratio"); pc_s = f" · P/C {pc}" if isinstance(pc, (int, float)) else ""
    muro = f" · muro puts {_dolar(opc['put_wall'])}" if isinstance(opc.get("put_wall"), (int, float)) else ""
    return (f"> └ **Opciones Deribit (Molina):** max pain {_dolar(opc['max_pain'])}{pc_s}{muro} "
            f"→ imán {_dot(opc.get('sesgo'))}\n")


def _lsr_md(snap) -> str:
    av = _b(snap, "avizor")
    if not isinstance(av.get("lsr"), (int, float)):
        return ""
    return (f"> └ **Ratio L/S cuentas (Molina):** {_r(av['lsr'], 2)} · "
            f"{av.get('lsr_lectura','—')} ({av.get('lsr_tend','—')}) {_dot(av.get('lsr_sesgo'))}\n")


def _reloj_md(snap) -> str:
    ob = _b(snap, "intermercado").get("oro_btc") or {}
    if not isinstance(ob.get("tend"), str):
        return ""
    return f"\n> └ **Reloj oro/BTC (Molina):** {ob.get('tend')} {_dot(ob.get('sesgo'))}\n"


def _opciones_tg(snap) -> str:
    opc = _b(snap, "opciones")
    if not isinstance(opc.get("max_pain"), (int, float)):
        return ""
    pc = opc.get("pc_ratio"); pc_s = f" P/C {pc}" if isinstance(pc, (int, float)) else ""
    return f"🎲 **Opciones (Molina):** max pain {_dolar(opc['max_pain'])}{pc_s} {_dot(opc.get('sesgo'))}"


def _reloj_tg(snap) -> str:
    ob = _b(snap, "intermercado").get("oro_btc") or {}
    if not isinstance(ob.get("tend"), str):
        return ""
    return f"🕰️ **Reloj oro/BTC (Molina):** {ob.get('tend')} {_dot(ob.get('sesgo'))}"


def _fng_frag(snap) -> str:
    se = _b(snap, "sentimiento")
    if not isinstance(se.get("fng"), (int, float)):
        return ""
    return f" · F&G {se['fng']} ({se.get('clasif','')})"


def _ciclo_flujo_md(snap) -> str:
    return f"\n> **Ciclo & flujo (Molina):** {_molina_veredicto(snap)}\n"


def _molina_veredicto(snap) -> str:
    av = _b(snap, "avizor"); se = _b(snap, "sentimiento"); oc = _b(snap, "onchain")
    mv = oc.get("young_mvrv_7d")
    ciclo_alc = (isinstance(mv, (int, float)) and mv < 1) or se.get("contrarian") == "alcista"
    ciclo_baj = (isinstance(mv, (int, float)) and mv > 1.5) or se.get("contrarian") == "bajista"
    flujo_alc = av.get("lsr_sesgo") == "alcista"
    flujo_baj = av.get("lsr_sesgo") == "bajista"
    if ciclo_alc and flujo_alc:
        return "**ciclo y flujo alineados al alza** → la estructura propone y el flujo acompaña: acumular en soporte."
    if ciclo_alc and flujo_baj:
        return "el **ciclo propone acumular** (barato/miedo) pero el **flujo aún NO dispone** (masa larga): por tramos, sin perseguir; esperar que el ratio se enfríe + absorción en CVD."
    if ciclo_baj and flujo_baj:
        return "**ciclo y flujo bajistas** → ni estructura ni flujo acompañan: defensivos, nada de cuchillos."
    if ciclo_baj and flujo_alc:
        return "**flujo mejora pero el ciclo sigue caro** → rebote posible, no suelo de fondo: solo swing, no acumulación de ciclo."
    return "señales mixtas → trabajar el presente: dejar los dos escenarios abiertos y confirmar con el flujo (CVD)."


# _molina_md / _molina_tg / _molina_filas eliminados: la caja Molina se disolvió
# en sus capas (ver helpers _opciones_md, _lsr_md, _reloj_md y _ciclo_flujo_md).


# ───────────────────────── PULSO 4H ─────────────────────────
def _pulso(snap) -> dict:
    m = _b(snap, "medias"); av = _b(snap, "avizor"); fic = _b(snap, "ficha")
    precio = _dolar(m.get("precio"))
    sx = f"{fic.get('sesgo',{}).get('x')}/4" if fic.get("sesgo") else "s/d"
    nc = fic.get("nivel_clave", {})
    camb = _cambios_tg(snap, "pulso_4h")   # se calcula UNA vez (escribe caché) y se reutiliza
    pdf = f"""{_cabecera_md(snap, camb, "Qué hago")}

## ⚡ Pulso 4H

BTC **{precio}** · sesgo técnico de la ficha **{sx}** (cuántas señales alcistas de 4).

{_avizor_bloque(snap)}
{_confluencia_md(snap)}
## 🧭 Lectura
""" + "\n".join(f"- {b}" for b in _lectura_bullets(snap))
    tg = _unir(
        f"⚡ **CARMON · Pulso 4H** — BTC **{precio}** · sesgo {sx}",
        f"🧭 **Qué hago:** {_que_hago(snap)}",
        camb,
        _avizor_linea(av),
        _niveles_dist_tg(snap) or (f"🎯 Nivel clave: **{_dolar(nc.get('precio'))}**" if nc.get("precio") else ""),
        _capas_tg(snap),
        "_Cero apalancamiento._",
    )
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
    camb = _cambios_tg(snap, "diario")   # se calcula UNA vez (escribe caché) y se reutiliza
    pdf = f"""{_cabecera_md(snap, camb, "Qué hago hoy")}

## 📊 Mercado

BTC **{precio}** · {'sobre' if (m.get('sma365_dist') or 0) >= 0 else 'bajo'} SMA365 ({_pct(m.get('sma365_dist'))}) · {'sobre' if (m.get('sma90_dist') or 0) >= 0 else 'bajo'} SMA90 ({_pct(m.get('sma90_dist'))}).
Dominancia BTC {_dom(dom.get('btc_d'))}% · USDT {_dom(dom.get('usdt_d'))}% · {dom.get('cuadrante','s/d')}.

> **Lectura:** régimen **{estado}** ({n}/6). {_que_es_regimen(estado)}
{_reloj_md(snap)}
{_tecnico_mtf_md(snap)}
{_avizor_bloque(snap)}
## ⛓️ On-chain

LTH SOPR (7D): **{_r(oc.get('lth_sopr_7d'))}** · Young MVRV **{_r(oc.get('young_mvrv_7d'))}** · Coste STH **{_dolar(oc.get('coste_sth'))}** · Coste LTH **{_dolar(oc.get('coste_lth'))}**{_sth_pl_frag(snap)}{_fng_frag(snap)}.

> **Lectura:** el **coste STH** es la invalidación (manos cortas en pérdidas si se pierde con fuerza); el **coste LTH** es el suelo de holders. SOPR<1 = los holders NO venden en pérdidas.{_ciclo_spot_md(snap)}
{_ciclo_flujo_md(snap)}
## ⚖️ Flujos · ETF + stablecoins

Neto del día ETF: **{_r(etf.get('neto_dia'), 1)}** M$ · 5 días: {_r(etf.get('neto_5d'), 1)} M$.

> **Lectura:** entradas = demanda institucional; salidas sostenidas = dinero cauto.{_stables_md(snap)}

{_calendario_md(snap)}
{_confluencia_md(snap)}
{_koncorde_spot(snap)}
{_escenarios_md(snap)}
## 🎯 Niveles de referencia

{_niveles_md(snap)}

{_plan_md(snap)}"""
    tg = _unir(
        f"☀️ **CARMON · Diario** — **{estado} ({n}/6)** · BTC **{precio}**",
        f"🧭 **Qué hago hoy:** {_que_hago(snap)}",
        camb,
        _capas_tg(snap),
        _tecnico_mtf_tg(snap),
        _avizor_linea(av),
        _atas_tg(snap),
        _opciones_tg(snap),
        _onchain_tg(snap),
        _ciclo_spot_tg(snap),
        _flujos_tg(snap),
        _reloj_tg(snap),
        _niveles_dist_tg(snap),
        _calendario_tg(snap),
        "_Cero apalancamiento._",
    )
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
    camb = _cambios_tg(snap, "semanal")   # se calcula UNA vez (escribe caché) y se reutiliza
    pdf = f"""{_cabecera_md(snap, camb, "Posicionamiento")}

## 🎯 Las 3 preguntas del inversor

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

{_tecnico_mtf_md(snap)}
{_avizor_bloque(snap)}
## ⛓️ On-chain de fondo

LTH SOPR (7D) {_r(oc.get('lth_sopr_7d'))} · Young MVRV {_r(oc.get('young_mvrv_7d'))} · Coste STH {sth} · Coste LTH {_dolar(oc.get('coste_lth'))}{_fng_frag(snap)}.

> **Lectura:** MVRV<1 y SOPR<1 = cohortes bajo coste medio y sin vender en pérdidas (frío, no caro). El **coste STH {sth}** es la bisagra entre corrección sana y deterioro.
{_ciclo_flujo_md(snap)}
## 🌐 Macro & intermercado

{corr or 'Intermercado: s/d.'}
Flujos ETF — neto 5 días: {_r(etf.get('neto_5d'), 1)} M$.
{_reloj_md(snap)}
> **Lectura:** correlación alta con bolsa USA = si Wall Street corrige, BTC acompaña. ETF en salidas = sin viento de cola institucional.

{_calendario_md(snap)}
{_confluencia_md(snap)}
{_koncorde_spot(snap, "koncorde_1w", tf="semanal")}
{_escenarios_md(snap)}
## 🎯 Arquitectura de precios

{_niveles_md(snap)}

{_compras_spot(snap)}
{_plan_md(snap)}"""
    tg = _unir(
        f"📅 **CARMON · Semanal** — **{estado} ({n}/6)** · BTC **{precio}**",
        f"🧭 **Posicionamiento:** {_que_hago(snap)}",
        camb,
        _capas_tg(snap),
        f"🧭 Régimen {n}/6 · precio {_pct(m.get('sma365_dist'))} vs SMA365",
        _tecnico_mtf_tg(snap),
        _atas_tg(snap),
        _opciones_tg(snap),
        _onchain_tg(snap),
        _macro_tg(snap),
        _spot_tg(snap).strip(),
        _niveles_dist_tg(snap),
        _calendario_tg(snap),
    )
    return {"pdf": pdf, "telegram": tg}


def redactar(snap: dict, tipo: str) -> dict:
    fn = {"pulso_4h": _pulso, "diario": _diario, "semanal": _semanal}.get(tipo, _diario)
    return fn(snap)
