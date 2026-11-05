"""
Ficha de confluencias CARMON — render negro-dorado (matplotlib → PNG).
Velas + EMA50/100/200 + niveles puntuados + RSI + MACD + funding + rango + sesgo X/4.
Spec: ficha-tecnica-visual.md §5c. Indicadores Wilder.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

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


def _adx(df, n=14):
    h, l = df["high"], df["low"]; up, dn = h.diff(), -l.diff()
    plus = np.where((up > dn) & (up > 0), up, 0.0); minus = np.where((dn > up) & (dn > 0), dn, 0.0)
    atr = _atr(df, n)
    pdi = 100 * M.rma(pd.Series(plus, index=df.index), n) / atr
    mdi = 100 * M.rma(pd.Series(minus, index=df.index), n) / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return M.rma(dx, n)


def indicadores(df):
    c = df["close"]; macd, sig, hist = M.macd(c)
    return {"ema50": M.ema(c, 50), "ema100": M.ema(c, 100), "ema200": M.ema(c, 200),
            "rsi": M.rsi(c, 14), "macd": macd, "sig": sig, "hist": hist,
            "atr": _atr(df), "adx": _adx(df)}


def _pivotes(df, k=3):
    altos, bajos = [], []; hi, lo = df["high"].values, df["low"].values
    for i in range(k, len(df) - k):
        if hi[i] == max(hi[i - k:i + k + 1]): altos.append(hi[i])
        if lo[i] == min(lo[i - k:i + k + 1]): bajos.append(lo[i])
    return altos, bajos


def _clusteriza(pivs, atr):
    if not pivs: return []
    pivs = sorted(pivs); g = [[pivs[0]]]
    for p in pivs[1:]:
        (g[-1] if p - g[-1][-1] <= 0.5 * atr else g.append([p]) or g[-1]).append(p) if False else None
        if p - g[-1][-1] <= 0.5 * atr: g[-1].append(p)
        else: g.append([p])
    return [{"precio": float(np.mean(x)), "toques": len(x)} for x in g]


def _score(n, emas, atr):
    s = 1
    if n["toques"] >= 2: s += 1
    if n["toques"] >= 4: s += 1
    if any(abs(n["precio"] - e) < 0.5 * atr for e in emas): s += 1
    return min(s, 5)


def niveles(df, ind, precio):
    atr = float(ind["atr"].iloc[-1]); emas = [float(ind[e].iloc[-1]) for e in ("ema50", "ema100", "ema200")]
    altos, bajos = _pivotes(df)
    res = sorted([{**n, "score": _score(n, emas, atr)} for n in _clusteriza(altos, atr) if n["precio"] > precio], key=lambda x: x["precio"])[:3]
    sop = sorted([{**n, "score": _score(n, emas, atr)} for n in _clusteriza(bajos, atr) if n["precio"] < precio], key=lambda x: -x["precio"])[:3]
    todos = res + sop
    return {"resistencias": res, "soportes": sop,
            "nivel_clave": max(todos, key=lambda x: x["score"]) if todos else None}


def rango(df, ind):
    atr = float(ind["atr"].iloc[-1]); precio = float(df["close"].iloc[-1])
    for w in range(90, 17, -4):
        if w > len(df): continue
        v = df.iloc[-w:]; techo, suelo = float(v["high"].max()), float(v["low"].min()); amp = techo - suelo
        if amp > 0 and amp / suelo <= 0.06 and amp >= 2.5 * atr:
            zt = max(0.35 * atr, 0.12 * amp)
            if (v["high"] >= techo - zt).sum() >= 2 and (v["low"] <= suelo + zt).sum() >= 2:
                est = "ROTURA ↑" if precio > techo else ("ROTURA ↓" if precio < suelo else "DENTRO")
                return {"techo": techo, "suelo": suelo, "estado": est}
    return None


def lectura_funding(f, neutral=0.0001, ligero=0.0003):
    a = abs(f); et = "neutral" if a < neutral else ("ligero" if a < ligero else "cargado")
    return et, ("largos pagan" if f > 0 else "cortos pagan")


def sesgo(ind, precio):
    e50, e100, e200 = (float(ind[e].iloc[-1]) for e in ("ema50", "ema100", "ema200"))
    checks = {"precio > EMA50": precio > e50,
              "MACD > señal": float(ind["macd"].iloc[-1]) > float(ind["sig"].iloc[-1]),
              "RSI > 50": float(ind["rsi"].iloc[-1]) > 50,
              "EMAs alcistas": e50 > e100 > e200}
    return {"checks": checks, "x": sum(checks.values())}


def _vela(ax, i, o, h, l, c, w=0.6):
    col = VERDE if c >= o else ROJO
    ax.plot([i, i], [l, h], color=col, lw=0.6, zorder=2)
    ax.add_patch(Rectangle((i - w / 2, min(o, c)), w, abs(c - o) or 1, facecolor=col, edgecolor=col, zorder=3))


def render(df, funding, precio_vivo, out_path, tf="4H", activo="BTCUSDT"):
    ind = indicadores(df); niv = niveles(df, ind, precio_vivo); rng = rango(df, ind); sg = sesgo(ind, precio_vivo)
    fet, fsigno = lectura_funding(funding)
    n = len(df); x = np.arange(n); x0 = max(0, n - 120)

    fig = plt.figure(figsize=(13, 8.5), facecolor=BG)
    gs = fig.add_gridspec(3, 2, width_ratios=[3.1, 1], height_ratios=[3, 0.9, 0.9],
                          hspace=0.08, wspace=0.03, left=0.055, right=0.985, top=0.9, bottom=0.06)
    axp = fig.add_subplot(gs[0, 0]); axr = fig.add_subplot(gs[1, 0], sharex=axp)
    axm = fig.add_subplot(gs[2, 0], sharex=axp); axs = fig.add_subplot(gs[:, 1])
    for ax in (axp, axr, axm):
        ax.set_facecolor(PANEL); ax.grid(color=GRID, lw=0.4, alpha=0.6); ax.tick_params(colors=MUT, labelsize=7)
        for s in ax.spines.values(): s.set_color(GRID)

    for i in range(x0, n):
        _vela(axp, i, df["open"].iloc[i], df["high"].iloc[i], df["low"].iloc[i], df["close"].iloc[i])
    for e, col, lab in [("ema50", GOLD, "EMA50"), ("ema100", AZUL, "EMA100"), ("ema200", MUT, "EMA200")]:
        axp.plot(x, ind[e], color=col, lw=1.1, label=lab, zorder=1)
    for r in niv["resistencias"]: axp.axhline(r["precio"], color=ROJO, lw=0.7, ls="--", alpha=0.6)
    for s in niv["soportes"]: axp.axhline(s["precio"], color=VERDE, lw=0.7, ls="--", alpha=0.6)
    if niv["nivel_clave"]: axp.axhline(niv["nivel_clave"]["precio"], color=GOLD, lw=1.4, alpha=0.9)
    axp.axhline(precio_vivo, color=TXT, lw=0.8, ls=":", alpha=0.7)
    axp.set_xlim(x0 - 1, n + 6)
    lo = float(df["low"].iloc[x0:].min()); hi = float(df["high"].iloc[x0:].max()); mg = (hi - lo) * 0.06
    axp.set_ylim(lo - mg, hi + mg)
    axp.legend(loc="upper left", fontsize=7, facecolor=PANEL, edgecolor=GRID, labelcolor=TXT)
    axp.set_ylabel("Precio", color=MUT, fontsize=8)
    axp.set_title(f"{activo} · {tf} · CARMON", color=GOLD, fontsize=13, fontweight="bold", loc="left", pad=28)
    axp.text(0.0, 1.03, f"${precio_vivo:,.0f}", transform=axp.transAxes, color=TXT, fontsize=16, fontweight="bold")

    axr.plot(x, ind["rsi"], color=GOLD, lw=1)
    axr.axhline(70, color=ROJO, lw=0.5, ls="--"); axr.axhline(30, color=VERDE, lw=0.5, ls="--"); axr.axhline(50, color=MUT, lw=0.4, alpha=0.5)
    axr.set_ylim(0, 100); axr.set_ylabel("RSI", color=MUT, fontsize=8)
    axm.bar(x, ind["hist"], color=[VERDE if h >= 0 else ROJO for h in ind["hist"]], width=0.7)
    axm.plot(x, ind["macd"], color=GOLD, lw=0.9); axm.plot(x, ind["sig"], color=AZUL, lw=0.9)
    axm.axhline(0, color=MUT, lw=0.4); axm.set_ylabel("MACD", color=MUT, fontsize=8)
    locs = np.linspace(x0, n - 1, 6, dtype=int)
    axm.set_xticks(locs); axm.set_xticklabels([df.index[i].strftime("%d-%b") for i in locs])
    axp.tick_params(labelbottom=False); axr.tick_params(labelbottom=False)

    axs.set_facecolor(BG); axs.axis("off"); y = [0.98]
    def L(t, col=TXT, sz=8.5, dy=0.038, b=False):
        axs.text(0.02, y[0], t, transform=axs.transAxes, color=col, fontsize=sz, fontweight="bold" if b else "normal", va="top"); y[0] -= dy
    e50, e100, e200 = (float(ind[e].iloc[-1]) for e in ("ema50", "ema100", "ema200"))
    orden = "alcista" if e50 > e100 > e200 else ("bajista" if e50 < e100 < e200 else "mixto")
    L("CONFLUENCIAS", GOLD, 10, 0.05, True)
    L(f"EMAs: orden {orden}"); L(f"RSI14: {float(ind['rsi'].iloc[-1]):.0f}  ·  ADX14: {float(ind['adx'].iloc[-1]):.0f}")
    L(f"MACD: {'alcista' if float(ind['macd'].iloc[-1])>float(ind['sig'].iloc[-1]) else 'bajista'}"); y[0] -= 0.015
    L("FUNDING", GOLD, 10, 0.05, True)
    L(f"{funding*100:.3f}%/8h · {fet}", ROJO if fet == "cargado" else TXT); L(f"({fsigno})", MUT, 8); y[0] -= 0.015
    L("RANGO", GOLD, 10, 0.05, True)
    if rng: L(f"${rng['suelo']:,.0f} – ${rng['techo']:,.0f}"); L(f"estado: {rng['estado']}", GOLD if "ROTURA" in rng["estado"] else TXT)
    else: L("sin rango claro (tendencia)")
    y[0] -= 0.015; L("NIVEL CLAVE", GOLD, 10, 0.05, True)
    if niv["nivel_clave"]:
        nc = niv["nivel_clave"]; L(f"${nc['precio']:,.0f}  " + "●" * nc["score"] + "○" * (5 - nc["score"]), GOLD)
    y[0] -= 0.015; L(f"SESGO  {sg['x']}/4", GOLD, 10, 0.05, True)
    for k, v in sg["checks"].items(): L(f"{'✓' if v else '✗'} {k}", VERDE if v else ROJO, 8, 0.032)
    axs.text(0.02, 0.02, "Orienta, no ejecuta · no es asesoramiento", transform=axs.transAxes, color=MUT, fontsize=6.5, va="bottom", style="italic")

    fig.savefig(out_path, facecolor=BG, dpi=130); plt.close(fig)
    return {"out": out_path, "niveles": niv, "rango": rng, "sesgo": sg,
            "funding_lectura": fet, "rsi": float(ind["rsi"].iloc[-1]), "orden_emas": orden}
