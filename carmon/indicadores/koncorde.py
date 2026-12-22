"""
Koncorde v2 (Blai5) — cálculo en Python FIEL a la fuente del lienzo de Carlos.

Áreas:  azul = manos fuertes (NVI) · verde = la MONTAÑA (marrón + oscp) ·
        marrón = tendencia (RSI+MFI+BollOsc+Stoch) · media = EMA(marrón,15) = la LÍNEA verde.

Señal de COMPRA SPOT (regla Bitman del lienzo + confluencia de tendencia):
  - COMPRA        : la MONTAÑA (verde) cruza por ENCIMA de la MEDIA (línea), sobre 0
                    **Y** el AO acompaña (AO>0, o AO<0 con ≥N barras verdes subiendo).
  - SALIDA        : la verde cae por DEBAJO de la media + AO en descenso.
  - BAJISTA fuerte: la MONTAÑA desaparece por DEBAJO de 0.

AO (Awesome Oscillator) = SMA(hl2,5) − SMA(hl2,34). Su posición respecto a 0 marca la
tendencia (regla Bitman). Fuentes gratis (OHLCV que ya baja el bot).
"""
from __future__ import annotations

import pandas as pd

from .. import load_config

# ── parámetros por defecto (Blai5 v2) ──
_M = 15        # EMA de pvi/nvi/marrón
_MAXMIN = 90   # ventana para escalar oscp/azul
_RSI = 14
_MFI = 14
_BB = 25
_BB_MULT = 2.0
_STOCH = 21
_STOCH_SMOOTH = 3
_AO_RAPIDA = 5
_AO_LENTA = 34


_AO_BARRAS = 3   # barras verdes seguidas (AO subiendo) para armar la entrada con AO<0


def _params() -> dict:
    k = (load_config().get("koncorde") or {})
    return {
        "m": int(k.get("m", _M)),
        "maxmin": int(k.get("maxmin", _MAXMIN)),
        "montana": str(k.get("montana", "verde")),  # verde | azul | marron
        "ao_barras": int(k.get("ao_barras_verdes", _AO_BARRAS)),
    }


def _ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def _rsi(s: pd.Series, n: int) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0.0)
    dn = (-d).clip(lower=0.0)
    rma_up = up.ewm(alpha=1.0 / n, adjust=False).mean()
    rma_dn = dn.ewm(alpha=1.0 / n, adjust=False).mean()
    rs = rma_up / rma_dn.replace(0.0, pd.NA)
    return (100.0 - 100.0 / (1.0 + rs)).fillna(100.0)


def _mfi(h, l, c, vol, n: int) -> pd.Series:
    # Blai5: src=hlc3; upper = Σ vol·src (cuando src sube), lower = Σ vol·src (cuando src baja)
    src = (h + l + c) / 3.0
    flujo = vol * src
    ch = src.diff()
    upper = flujo.where(ch > 0, 0.0).rolling(n).sum()
    lower = flujo.where(ch < 0, 0.0).rolling(n).sum()
    rs = upper / lower.replace(0.0, pd.NA)
    return (100.0 - 100.0 / (1.0 + rs)).fillna(50.0)


def _stoch(tprice, h, l, n: int, suav: int) -> pd.Series:
    ll = l.rolling(n).min()
    hh = h.rolling(n).max()
    k = 100.0 * (tprice - ll) / (hh - ll).replace(0.0, pd.NA)
    return k.rolling(suav).mean()


def _pvi_nvi(c: pd.Series, vol: pd.Series):
    """PVI/NVI estilo Blai5: incremento = variación% · volumen actual; arrancan en 0."""
    cv = c.pct_change().fillna(0.0).to_numpy()
    v = vol.to_numpy()
    pvi = [0.0]
    nvi = [0.0]
    for i in range(1, len(v)):
        if v[i] > v[i - 1]:
            pvi.append(pvi[-1] + cv[i] * v[i]); nvi.append(nvi[-1])
        elif v[i] < v[i - 1]:
            nvi.append(nvi[-1] + cv[i] * v[i]); pvi.append(pvi[-1])
        else:
            pvi.append(pvi[-1]); nvi.append(nvi[-1])
    return pd.Series(pvi, index=c.index), pd.Series(nvi, index=c.index)


def _ao(h: pd.Series, l: pd.Series) -> pd.Series:
    hl2 = (h + l) / 2.0
    return hl2.rolling(_AO_RAPIDA).mean() - hl2.rolling(_AO_LENTA).mean()


def series(df: pd.DataFrame) -> pd.DataFrame:
    """DataFrame con azul, verde, marron, media (Koncorde v2) + ao."""
    p = _params()
    m, mm = p["m"], p["maxmin"]
    o, h, l, c, vol = df["open"], df["high"], df["low"], df["close"], df["volume"]
    tprice = (o + h + l + c) / 4.0

    pvi, nvi = _pvi_nvi(c, vol)
    pvim = _ema(pvi, m)
    nvim = _ema(nvi, m)
    pvi_rng = (pvim.rolling(mm).max() - pvim.rolling(mm).min()).replace(0.0, pd.NA)
    nvi_rng = (nvim.rolling(mm).max() - nvim.rolling(mm).min()).replace(0.0, pd.NA)
    oscp = (pvi - pvim) * 100.0 / pvi_rng
    azul = (nvi - nvim) * 100.0 / nvi_rng

    xrsi = _rsi(tprice, _RSI)
    xmf = _mfi(h, l, c, vol, _MFI)
    basis = tprice.rolling(_BB).mean()
    dev = _BB_MULT * tprice.rolling(_BB).std(ddof=0)
    ob2 = (2.0 * dev).replace(0.0, pd.NA)          # upper - lower
    bollosc = (tprice - basis) / ob2 * 100.0
    stoc = _stoch(tprice, h, l, _STOCH, _STOCH_SMOOTH)

    marron = (xrsi + xmf + bollosc + stoc / 3.0) / 2.0
    verde = marron + oscp
    media = _ema(marron, m)

    return pd.DataFrame({"azul": azul, "verde": verde, "marron": marron,
                         "media": media, "ao": _ao(h, l)})


def _barras_seguidas(ao: pd.Series, verde: bool) -> int:
    """Nº de barras del AO seguidas al final de un color (verde = diff>0 subiendo; roja = diff<0)."""
    diff = ao.diff()
    n = 0
    for d in reversed(diff.tolist()):
        if d is None:
            break
        if (verde and d > 0) or (not verde and d < 0):
            n += 1
        else:
            break
    return n


def paquete(df: pd.DataFrame) -> dict:
    """Snapshot Koncorde (vale para cualquier TF: pásale df diario o semanal).

    Lógica de Carlos (alineada con el indicador/estrategia de TradingView):
      ENTRADA
        - CRUCE (setup/preparación): la MONTAÑA (verde) cruza por ENCIMA de la media,
          sobre 0 → se AVISA siempre (estado cruce_aviso).
        - GATILLO: AO ya >0, o AO<0 con ≥N barras verdes seguidas (subiendo hacia 0).
        - COMPRA = estar en cruce (montaña>media>0) + gatillo AO.
      SALIDA
        - la VERDE cae por DEBAJO de la media + AO en descenso
          (AO<0, o AO>0 con ≥N barras rojas seguidas) → VENTA / reducir.
      La montaña bajo 0 = bajista fuerte.
    """
    p = _params()
    k = series(df).dropna()
    if len(k) < 2:
        return {"_error": "koncorde sin datos suficientes"}
    montana_col = p["montana"] if p["montana"] in ("verde", "azul", "marron") else "verde"
    N = p["ao_barras"]

    hoy, ayer = k.iloc[-1], k.iloc[-2]
    montana = float(hoy[montana_col]); montana_ayer = float(ayer[montana_col])
    media = float(hoy["media"]);       media_ayer = float(ayer["media"])
    ao = float(hoy["ao"]);             ao_ayer = float(ayer["ao"])
    ao_alcista = ao > 0
    ao_subiendo = ao > ao_ayer
    verdes = _barras_seguidas(k["ao"], verde=True)
    rojas = _barras_seguidas(k["ao"], verde=False)

    # ── ENTRADA ── (la VERDE/montaña cruza por encima de la media)
    cruzado = montana > media and montana > 0 and media > 0            # setup / zona de compra
    cruce_hoy = (montana_ayer <= media_ayer) and cruzado              # el cruce ocurre HOY (preparación)
    ao_gatillo = bool(ao_alcista or (ao < 0 and verdes >= N))         # gatillo alcista del AO
    entrada = bool(cruzado and ao_gatillo)

    # ── SALIDA ── (la verde cae por debajo de la media)
    cruce_abajo_hoy = (montana_ayer >= media_ayer) and (montana < media)   # la verde sale por debajo
    ao_descenso = bool((not ao_alcista) or (ao_alcista and rojas >= N))    # AO en descenso
    salida = bool(cruce_abajo_hoy and ao_descenso)

    bajista_fuerte = bool(montana_ayer >= 0 and montana < 0)

    if salida:
        estado = "venta"
    elif entrada:
        estado = "compra"
    elif cruzado:
        estado = "cruce_aviso"           # setup armado; esperando gatillo AO
    elif cruce_abajo_hoy:
        estado = "salida_aviso"          # la media sale de la montaña, AO aún no desciende
    elif bajista_fuerte:
        estado = "bajista_fuerte"
    elif montana < 0:
        estado = "debil"
    else:
        estado = "neutral"

    try:
        fecha = str(k.index[-1].date())
        hoy_real = pd.Timestamp.utcnow().normalize()
        en_formacion = bool(k.index[-1].normalize() >= hoy_real)
    except Exception:  # noqa: BLE001
        fecha, en_formacion = None, False

    return {
        "montana": round(montana, 2),
        "media": round(media, 2),
        "azul": round(float(hoy["azul"]), 2),
        "marron": round(float(hoy["marron"]), 2),
        "montana_col": montana_col,
        "ao": round(ao, 2),
        "ao_alcista": ao_alcista,
        "ao_subiendo": ao_subiendo,
        "ao_barras_verdes": verdes,
        "ao_barras_rojas": rojas,
        "ao_barras_umbral": N,
        "ao_gatillo": ao_gatillo,
        "ao_descenso": ao_descenso,
        "cruzado": cruzado,
        "cruce_hoy": cruce_hoy,
        "cruce_abajo_hoy": cruce_abajo_hoy,
        "entrada": entrada,
        "salida": salida,
        "bajista_fuerte": bajista_fuerte,
        "estado": estado,
        "fecha": fecha,
        "en_formacion": en_formacion,
    }
