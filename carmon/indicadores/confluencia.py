"""
Confluencia top-down CARMON — funde S/R (pivotes) + EMAs 50/100/200 de varios TF
en UN solo mapa de zonas. Cada TF cuenta UNA vez por zona (peso W×3·D×2·4H×1 →
fuerza máx 6). Tolerancia ±0,6·ATR. Metodología dictada por Carlos (9-nov-2026).

Uso:
    from .indicadores import confluencia
    zonas = confluencia.mapa({"1W": df_w, "1D": df_d, "4H": df_4h}, precio)
Cada zona: {"precio","lo","hi","fuerza","tfs":[...],"items":[...],"rol":"R"/"S"}
"""
from __future__ import annotations
import numpy as np
import pandas as pd

PESOS = {"1W": 3, "1D": 2, "4H": 1}
K = {"1W": 3, "1D": 6, "4H": 10}          # ventana de pivote por TF
MIN_VELAS_EMA = {50: 55, 100: 90, 200: 140}  # histórico mínimo para fiarse de la EMA


def _atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return float(tr.ewm(alpha=1 / n, adjust=False).mean().iloc[-1])


def _pivotes(df, k):
    hi, lo = df["high"].values, df["low"].values
    out = []
    for i in range(k, len(df) - k):
        if hi[i] == max(hi[i - k:i + k + 1]): out.append(hi[i])
        if lo[i] == min(lo[i - k:i + k + 1]): out.append(lo[i])
    return out


def mapa(dfs: dict, precio: float, rango=0.16, tol_atr=0.6) -> list[dict]:
    """dfs: {tf: DataFrame(open/high/low/close)}. Devuelve zonas ordenadas de arriba a abajo."""
    ref = dfs["1D"] if dfs.get("1D") is not None else next(iter(dfs.values()))
    tol = tol_atr * _atr(ref)
    lo_r, hi_r = precio * (1 - rango), precio * (1 + rango)
    niveles = []  # (precio, etiqueta, tf)
    for tf, df in dfs.items():
        if df is None or len(df) < 20:
            continue
        c = df["close"]
        for per in (50, 100, 200):
            if len(df) < MIN_VELAS_EMA[per]:
                continue  # histórico insuficiente → no se fía
            v = float(c.ewm(span=per, adjust=False).mean().iloc[-1])
            if lo_r <= v <= hi_r:
                niveles.append((v, f"EMA{per}", tf))
        piv = sorted(set(round(p / (tol / 2)) * (tol / 2)
                         for p in _pivotes(df, K.get(tf, 6)) if lo_r <= p <= hi_r))
        merged = []
        for p in piv:
            if merged and p - merged[-1] <= tol:
                continue
            merged.append(p)
        for p in merged:
            niveles.append((p, "S/R", tf))

    niveles.sort()
    zonas = []
    for pr, lab, tf in niveles:
        if zonas and pr - zonas[-1]["ini"] <= tol:
            zonas[-1]["items"].append((pr, lab, tf)); zonas[-1]["tfs"].add(tf)
        else:
            zonas.append({"ini": pr, "items": [(pr, lab, tf)], "tfs": {tf}})

    out = []
    for z in zonas:
        ps = [p for p, _, _ in z["items"]]
        zc = float(np.mean(ps))
        fuerza = sum(PESOS.get(t, 1) for t in z["tfs"])  # cada TF una vez
        tfs = sorted(z["tfs"], key=lambda t: PESOS.get(t, 1), reverse=True)
        items = sorted(set(f"{lab} {tf}" for _, lab, tf in z["items"]),
                       key=lambda s: PESOS.get(s.split()[-1], 1), reverse=True)
        out.append({"precio": zc, "lo": min(ps), "hi": max(ps), "fuerza": fuerza,
                    "tfs": tfs, "items": items, "rol": "R" if zc > precio else "S"})
    out.sort(key=lambda z: -z["precio"])
    return out


def tabla_md(zonas: list[dict], precio: float, maxfilas=8) -> str:
    """Tabla markdown para el PDF."""
    if not zonas:
        return ""
    fil = ["| Zona | Fuerza | TFs | Qué la forma |", "|---|---|---|---|"]
    # priorizar zonas fuertes y cercanas
    orden = sorted(zonas, key=lambda z: (-z["fuerza"], abs(z["precio"] - precio)))[:maxfilas]
    for z in sorted(orden, key=lambda z: -z["precio"]):
        band = f"${z['lo']:,.0f}–{z['hi']:,.0f}" if z["hi"] - z["lo"] > 80 else f"${z['precio']:,.0f}"
        estr = "●" * z["fuerza"]
        rol = "🔴" if z["rol"] == "R" else "🟢"
        fil.append(f"| {rol} {band} | {estr} | {'+'.join(z['tfs'])} | {', '.join(z['items'])} |")
    return "\n".join(fil)


def top_zonas(zonas: list[dict], precio: float, n=3) -> str:
    """Resumen corto para Telegram: la resistencia y el soporte más fuertes cercanos."""
    if not zonas:
        return ""
    res = [z for z in zonas if z["rol"] == "R"]
    sop = [z for z in zonas if z["rol"] == "S"]
    partes = []
    if res:
        z = min(res, key=lambda z: z["precio"])
        partes.append(f"R ${z['precio']:,.0f} ({'●'*z['fuerza']})")
    if sop:
        z = max(sop, key=lambda z: z["precio"])
        partes.append(f"S ${z['precio']:,.0f} ({'●'*z['fuerza']})")
    return " · ".join(partes)
