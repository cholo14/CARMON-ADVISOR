"""
Ficha EJECUTIVA CARMON — chart card completo (matplotlib → PNG), negro-dorado.

Cabecera OHLC · velas + MA50/100/200 + niveles R1-R3/S1-S3 · RSI · MACD ·
paneles laterales: Análisis técnico · Escenario LONG (Entry/TP/Stop) ·
Escenario SHORT · Resumen (LONG%/SHORT% heurístico) · tabla de niveles.

Agnóstica: sirve para BTC, ETH, etc. (pasa el DataFrame y el símbolo).
El % LONG/SHORT es HEURÍSTICA técnica transparente, no forecast.
render() mantiene firma e inyecta el mismo resumen (niveles/sesgo) para run.py/alertas.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch

from .indicadores import medias as M

BG = "#0b0b0d"; PANEL = "#141418"; GRID = "#24242b"
TXT = "#e8e6df"; MUT = "#8a8780"; GOLD = "#e8b923"
VERDE = "#3fb68b"; ROJO = "#e5544b"; AZUL = "#5aa9e6"


def cargar_velas(path: str) -> pd.DataFrame:
    d = sorted(json.loads(open(path).read()), key=lambda v: v["ts"])
    return pd.DataFrame({
        "open": [float(v["open"]) for v in d], "high": [float(v["high"]) for v in d],
        "low": [float(v["low"]) for v in d], "close": [float(v["close"]) for v in d],
        "volume": [float(v["volume"]) for v in d],
    }, index=pd.to_datetime([v["ts"] for v in d]))


def _atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return M.rma(tr, n)


def _indic(df):
    c = df["close"]; macd, sig, hist = M.macd(c)
    # EMAs 50/100/200 (metodología CARMON 9-nov: EMA, no SMA). Claves 'ma*' por compatibilidad.
    return {"ma50": c.ewm(span=50, adjust=False).mean(), "ma100": c.ewm(span=100, adjust=False).mean(),
            "ma200": c.ewm(span=200, adjust=False).mean(),
            "rsi": M.rsi(c, 14), "macd": macd, "sig": sig, "hist": hist, "atr": _atr(df)}


def _pivotes(df, k=4):
    altos, bajos = [], []; hi, lo = df["high"].values, df["low"].values
    for i in range(k, len(df) - k):
        if hi[i] == max(hi[i - k:i + k + 1]): altos.append((i, hi[i]))
        if lo[i] == min(lo[i - k:i + k + 1]): bajos.append((i, lo[i]))
    return altos, bajos


def _clusteriza(vals, atr):
    if not vals: return []
    ps = sorted(v for _, v in vals); g = [[ps[0]]]
    for p in ps[1:]:
        if p - g[-1][-1] <= 0.6 * atr: g[-1].append(p)
        else: g.append([p])
    return [(float(np.mean(x)), len(x)) for x in g]


def _niveles(df, atr, precio):
    altos, bajos = _pivotes(df)
    res = sorted([p for p in _clusteriza(altos, atr) if p[0] > precio], key=lambda x: x[0])[:3]
    sop = sorted([p for p in _clusteriza(bajos, atr) if p[0] < precio], key=lambda x: -x[0])[:3]
    banda = 0.35 * atr
    descR = ["Resistencia más cercana", "Resistencia intermedia", "Oferta mayor / extensión"]
    descS = ["Soporte más cercano", "Soporte intermedio / zona MA", "Demanda más profunda"]
    R = [{"nombre": f"R{i+1}", "precio": p, "rango": (p - banda, p + banda), "desc": descR[i], "tipo": "Resistencia"}
         for i, (p, _) in enumerate(res)]
    S = [{"nombre": f"S{i+1}", "precio": p, "rango": (p - banda, p + banda), "desc": descS[i], "tipo": "Soporte"}
         for i, (p, _) in enumerate(sop)]
    return R, S


def _escenarios(precio, R, S, atr):
    long_sc = short_sc = None
    if S:
        e = S[0]["rango"]
        tps = [r["precio"] for r in R][:3]
        long_sc = {"entry": e, "tps": tps, "stop": S[0]["rango"][0] - 0.5 * atr}
    if R:
        e = R[0]["rango"]
        tps = [s["precio"] for s in S][:3]
        short_sc = {"entry": e, "tps": tps, "stop": R[0]["rango"][1] + 0.5 * atr}
    return long_sc, short_sc


def _heuristica(df, ind, precio):
    ma50 = float(ind["ma50"].iloc[-1]); ma200 = float(ind["ma200"].iloc[-1]) if not np.isnan(ind["ma200"].iloc[-1]) else ma50
    rsi = float(ind["rsi"].iloc[-1]); macd = float(ind["macd"].iloc[-1]); sig = float(ind["sig"].iloc[-1])
    señales = [precio > ma50, precio > ma200, ma50 > ma200, macd > sig, rsi > 50]
    alc = sum(señales); total = len(señales)
    long_pct = round(100 * alc / total)
    return {"long": long_pct, "short": 100 - long_pct, "golden": ma50 > ma200,
            "ma50": ma50, "ma200": ma200, "rsi": rsi, "macd": macd, "sig": sig,
            "hist": float(ind["hist"].iloc[-1])}


# ─────────────── render ───────────────
def _vela(ax, i, o, h, l, c, w=0.62):
    col = VERDE if c >= o else ROJO
    ax.plot([i, i], [l, h], color=col, lw=0.6, zorder=2)
    ax.add_patch(Rectangle((i - w / 2, min(o, c)), w, abs(c - o) or 1, facecolor=col, edgecolor=col, zorder=3))


def _caja(ax, x, y, w, h, titulo, color, lineas):
    ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="round,pad=0.006,rounding_size=0.015",
                                linewidth=1.3, edgecolor=color, facecolor=PANEL, transform=ax.transAxes, zorder=1))
    ax.text(x + 0.02, y - 0.03, titulo, transform=ax.transAxes, color=color, fontsize=9.5, fontweight="bold", va="top")
    yy = y - 0.075
    for t, c in lineas:
        ax.text(x + 0.02, yy, t, transform=ax.transAxes, color=c, fontsize=7.6, va="top")
        yy -= 0.032


def _zonas(ax, zonas, precio_vivo, n, ymin, ymax, tol):
    """Dibuja las zonas de confluencia en estilo aséptico: líneas finas, ●=fuerza."""
    SOP, RES = "#4d9e86", "#c56b63"
    for z in zonas or []:
        zc = z["precio"]
        if not (ymin <= zc <= ymax):
            continue
        col = RES if z["rol"] == "R" else SOP
        if z["fuerza"] >= 5:
            half = max(tol * 0.3, (z["hi"] - z["lo"]) / 2)
            ax.axhspan(zc - half, zc + half, color=col, alpha=0.05, zorder=1)
        ax.plot([0, n - 1], [zc, zc], color=col, lw=0.5 + 0.28 * z["fuerza"], alpha=0.5, zorder=1)
        ax.text(n + 0.6, zc, f"{'●'*z['fuerza']} {zc:,.0f}", color=col, fontsize=6.8,
                va="center", alpha=0.9 if z["fuerza"] >= 5 else 0.65, zorder=4)


def render(df, funding, precio_vivo, out_path, tf="1D", activo="BTCUSDT", zonas=None, avizor=None):
    ind = _indic(df); atr = float(ind["atr"].iloc[-1])
    R, S = _niveles(df, atr, precio_vivo)
    long_sc, short_sc = _escenarios(precio_vivo, R, S, atr)
    h = _heuristica(df, ind, precio_vivo)
    o, hi, lo, c = (float(df[k].iloc[-1]) for k in ("open", "high", "low", "close"))
    cambio = c - float(df["close"].iloc[-2]); cambio_pct = cambio / float(df["close"].iloc[-2]) * 100
    rsi_v = h["rsi"]

    n = len(df); x = np.arange(n); x0 = max(0, n - 220)
    fig = plt.figure(figsize=(16, 10), facecolor=BG)
    gs = fig.add_gridspec(4, 2, width_ratios=[3.05, 1], height_ratios=[3, 0.7, 0.7, 1.15],
                          hspace=0.12, wspace=0.03, left=0.05, right=0.985, top=0.93, bottom=0.04)
    axp = fig.add_subplot(gs[0, 0]); axr = fig.add_subplot(gs[1, 0], sharex=axp)
    axm = fig.add_subplot(gs[2, 0], sharex=axp); axlat = fig.add_subplot(gs[0:3, 1]); axtab = fig.add_subplot(gs[3, :])
    for ax in (axp, axr, axm):
        ax.set_facecolor(PANEL); ax.grid(color=GRID, lw=0.4, alpha=0.6); ax.tick_params(colors=MUT, labelsize=7)
        for s in ax.spines.values(): s.set_color(GRID)

    # cabecera
    fig.text(0.05, 0.965, f"{activo} · {tf} · CARMON", color=GOLD, fontsize=15, fontweight="bold")
    fig.text(0.05, 0.945, f"O {o:,.0f}  ·  H {hi:,.0f}  ·  L {lo:,.0f}  ·  C {c:,.0f}", color=TXT, fontsize=9)
    col_ch = VERDE if cambio >= 0 else ROJO
    fig.text(0.40, 0.945, f"Cambio: {cambio:+,.0f} ({cambio_pct:+.2f}%)", color=col_ch, fontsize=9, fontweight="bold")
    if avizor:  # referencia corta de avizor (Coinalyze) en la cabecera
        fnd = avizor.get("funding"); oic = avizor.get("oi_chg_24h")
        fnd_s = f"{fnd*100:+.3f}%/8h" if isinstance(fnd, (int, float)) else "s/d"
        oi_s = (f"{oic*100:+.1f}%" if isinstance(oic, (int, float)) else "s/d")
        fig.text(0.62, 0.945, f"Avizor · Funding {fnd_s} · OI {oi_s} · sesgo {avizor.get('sesgo','s/d')}",
                 color=GOLD, fontsize=8.5)

    # precio + MAs + niveles
    for i in range(x0, n):
        _vela(axp, i, df["open"].iloc[i], df["high"].iloc[i], df["low"].iloc[i], df["close"].iloc[i])
    for key, col, lab in [("ma50", AZUL, "EMA50"), ("ma100", ROJO, "EMA100"), ("ma200", VERDE, "EMA200")]:
        v = ind[key].iloc[-1]
        axp.plot(x, ind[key], color=col, lw=1.1, label=f"{lab}  {v:,.0f}" if not np.isnan(v) else lab, zorder=1)
    for r in R:
        axp.axhline(r["precio"], color=ROJO, lw=0.7, ls="--", alpha=0.55)
        axp.text(n + 1, r["precio"], r["nombre"], color=ROJO, fontsize=7, va="center")
    for s in S:
        axp.axhline(s["precio"], color=VERDE, lw=0.7, ls="--", alpha=0.55)
        axp.text(n + 1, s["precio"], s["nombre"], color=VERDE, fontsize=7, va="center")
    axp.axhline(precio_vivo, color=TXT, lw=0.7, ls=":", alpha=0.6)
    lo_v = float(df["low"].iloc[x0:].min()); hi_v = float(df["high"].iloc[x0:].max()); mg = (hi_v - lo_v) * 0.05
    axp.set_xlim(x0 - 1, n + 14); axp.set_ylim(lo_v - mg, hi_v + mg)
    _zonas(axp, zonas, precio_vivo, n, lo_v, hi_v, 0.6 * atr)   # confluencia S/R + EMAs (multi-TF)
    axp.legend(loc="upper left", fontsize=7.5, facecolor=PANEL, edgecolor=GRID, labelcolor=TXT, ncol=3)
    axp.set_ylabel("Precio (USD)", color=MUT, fontsize=8)

    # RSI
    axr.plot(x, ind["rsi"], color="#b06ad6", lw=1)
    axr.axhline(70, color=ROJO, lw=0.5, ls="--"); axr.axhline(30, color=VERDE, lw=0.5, ls="--")
    axr.set_ylim(0, 100); axr.set_ylabel("RSI", color=MUT, fontsize=8)
    axr.text(0.995, 0.86, f"RSI(14) {rsi_v:.1f}", transform=axr.transAxes, color="#b06ad6", fontsize=8, ha="right")

    # MACD
    axm.bar(x, ind["hist"], color=[VERDE if v >= 0 else ROJO for v in ind["hist"]], width=0.7)
    axm.plot(x, ind["macd"], color=AZUL, lw=0.9); axm.plot(x, ind["sig"], color=GOLD, lw=0.9)
    axm.axhline(0, color=MUT, lw=0.4); axm.set_ylabel("MACD", color=MUT, fontsize=8)
    locs = np.linspace(x0, n - 1, 6, dtype=int)
    axm.set_xticks(locs); axm.set_xticklabels([df.index[i].strftime("%d-%b") for i in locs])
    axp.tick_params(labelbottom=False); axr.tick_params(labelbottom=False)

    # paneles laterales
    axlat.set_facecolor(BG); axlat.axis("off")
    cruce = "SÍ" if h["golden"] else "NO"
    rsi_lab = ("sobrecompra" if rsi_v >= 70 else "fuerza" if rsi_v >= 55 else "neutral" if rsi_v >= 45 else "debilidad")
    macd_lab = "sobre señal (fortaleciéndose)" if h["macd"] > h["sig"] else "bajo señal (debilitándose)"
    _caja(axlat, 0.0, 1.0, 1.0, 0.195, "ANÁLISIS TÉCNICO", MUT, [
        (f"Precio {c:,.0f} {'sobre' if c > h['ma50'] else 'bajo'} EMA50 ({h['ma50']:,.0f})", TXT),
        (f"y {'sobre' if c > h['ma200'] else 'bajo'} EMA200 ({h['ma200']:,.0f}). Cruce dorado: {cruce}.", TXT),
        (f"RSI(14): {rsi_v:.1f} — {rsi_lab}.", TXT),
        (f"MACD {h['macd']:,.0f} vs señal {h['sig']:,.0f}; {macd_lab}.", TXT)])

    # AVIZOR (derivados, Coinalyze) — el puzzle que el gráfico no muestra
    if avizor:
        fnd_v = avizor.get("funding"); oi_v = avizor.get("oi_chg_24h")
        fnd_s = f"{fnd_v*100:+.3f}%/8h" if isinstance(fnd_v, (int, float)) else "s/d"
        oi_s2 = f"{oi_v*100:+.1f}%" if isinstance(oi_v, (int, float)) else "s/d"
        av_lineas = [(f"Funding {fnd_s} · OI {oi_s2}", TXT),
                     (f"Sesgo {avizor.get('sesgo','s/d')}", TXT),
                     ("Leer junto: divergencia CVD + OI", MUT)]
    else:
        av_lineas = [("s/d · Coinalyze en vivo", MUT)]
    _caja(axlat, 0.0, 0.775, 1.0, 0.14, "AVIZOR (derivados)", AZUL, av_lineas)

    def _scn(ax, y, titulo, color, sc):
        if not sc:
            _caja(ax, 0.0, y, 1.0, 0.17, titulo, color, [("sin nivel claro", MUT)]); return
        tps = " · ".join(f"{t:,.0f}" for t in sc["tps"]) or "s/d"
        _caja(ax, 0.0, y, 1.0, 0.17, titulo, color, [
            (f"Entry: {sc['entry'][0]:,.0f} – {sc['entry'][1]:,.0f}", TXT),
            (f"TP: {tps}", TXT),
            (f"Stop: {sc['stop']:,.0f}", TXT),
            ("Zona, no orden · heurística.", MUT)])
    _scn(axlat, 0.60, "ESCENARIO LONG", VERDE, long_sc)
    _scn(axlat, 0.405, "ESCENARIO SHORT", ROJO, short_sc)
    sesgo_txt = "alcista" if h["long"] > 55 else "bajista" if h["long"] < 45 else "neutral / mixto"
    _caja(axlat, 0.0, 0.21, 1.0, 0.17, "RESUMEN", GOLD, [
        (f"Sesgo: {sesgo_txt}.", TXT),
        (f"Precio entre EMA50 y EMA200: opera los niveles.", MUT),
        (f"LONG {h['long']}%   /   SHORT {h['short']}%", GOLD)])

    # tabla de niveles
    axtab.axis("off"); axtab.set_facecolor(BG)
    filas = [["NIVEL", "TIPO", "PRECIO (USD)", "DESCRIPCIÓN"]]
    for r in reversed(R):
        filas.append([r["nombre"], r["tipo"], f"{r['rango'][0]:,.0f} – {r['rango'][1]:,.0f}", r["desc"]])
    for s in S:
        filas.append([s["nombre"], s["tipo"], f"{s['rango'][0]:,.0f} – {s['rango'][1]:,.0f}", s["desc"]])
    tabla = axtab.table(cellText=filas[1:], colLabels=filas[0], loc="center",
                        colWidths=[0.08, 0.16, 0.22, 0.54], cellLoc="left")
    tabla.auto_set_font_size(False); tabla.set_fontsize(8); tabla.scale(1, 1.35)
    for (ri, ci), cell in tabla.get_celld().items():
        cell.set_edgecolor(GRID); cell.set_facecolor(PANEL if ri else "#1c1c22")
        esR = ri > 0 and filas[ri][1] == "Resistencia"
        cell.set_text_props(color=(GOLD if ri == 0 else (ROJO if esR and ci == 0 else VERDE if ri > 0 and ci == 0 else TXT)),
                            fontweight="bold" if ri == 0 or ci == 0 else "normal")

    fig.savefig(out_path, facecolor=BG, dpi=120); plt.close(fig)
    return {"out": out_path, "niveles": {"nivel_clave": ({"precio": R[0]["precio"], "score": 4} if R else None)},
            "sesgo": {"x": sum([c > h["ma50"], h["macd"] > h["sig"], rsi_v > 50, h["golden"]])},
            "rango": None, "long_pct": h["long"]}
