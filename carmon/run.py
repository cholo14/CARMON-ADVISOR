"""
Orquestador CARMON (Fase 3) — punto de entrada que cada cron de GitHub Actions ejecuta.

  python -m carmon.run pulso_4h | diario | semanal | alertas

Flujo de un informe: recoge datos → snapshot → ficha(s) → redacta → PDF → Telegram.
Fichas: pulso 4H solo BTC; diario/semanal BTC + ETH. Redacción: Claude si hay
ANTHROPIC_API_KEY, si no plantillas locales (gratis). Alertas no redactan.
"""
from __future__ import annotations
import os
import sys
import datetime as dt

from . import DATA
from .run_fetch import recoger
from .fetchers import precio
from . import ficha, redactor, plantilla, pdf, escaner, estado_json
from .indicadores import confluencia
from .run_alertas import ciclo as ciclo_alertas
from .notificador import telegram

TIPOS = ("pulso_4h", "diario", "semanal", "alertas", "escaner", "estado")

# Ficha = TF del informe (metodología 9-nov): 4H→4h · Diario→1d · Semanal→1w.
TF_FICHA = {"pulso_4h": "4h", "diario": "1d", "semanal": "1w"}


def _confluencia(symbol: str, precio_vivo: float):
    """Mapa de confluencia S/R + EMAs multi-TF (1W/1D/4H). Degrada a None si falla."""
    try:
        dfs = {"1W": precio.a_dataframe(precio.fetch(symbol=symbol, interval="1w", limit=260)),
               "1D": precio.a_dataframe(precio.fetch(symbol=symbol, interval="1d", limit=400)),
               "4H": precio.a_dataframe(precio.fetch(symbol=symbol, interval="4h", limit=400))}
        return confluencia.mapa(dfs, precio_vivo)
    except Exception as e:  # noqa: BLE001 — la confluencia es complemento
        print(f"  ⚠️  confluencia no disponible ({str(e)[:60]})")
        return None


def _spot_fib(symbol: str, ventana: int = 180):
    """Mapa Fib del último impulso (swing low→high) para Compras Spot. Elliott = manual."""
    try:
        df = precio.a_dataframe(precio.fetch(symbol=symbol, interval="1d", limit=400))
        sub = df.tail(ventana)
        lo = float(sub["low"].min()); lo_i = sub["low"].idxmin()
        hi = float(sub.loc[lo_i:]["high"].max())
        if hi <= lo:
            return None
        rng = hi - lo
        return {"swing_low": lo, "swing_high": hi,
                "fib": {str(r): hi - rng * r for r in (0.382, 0.5, 0.618, 0.786)}}
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠️  Fib spot no disponible ({str(e)[:50]})")
        return None


def _render_ficha(symbol: str, tf: str, funding: float | None, avizor: dict | None = None):
    velas = precio.fetch(symbol=symbol, interval=tf, limit=400)
    df = precio.a_dataframe(velas)
    precio_vivo = float(df["close"].iloc[-1])
    zonas = _confluencia(symbol, precio_vivo)
    out = str(DATA / f"ficha-{symbol.lower()}-{tf}.png")
    r = ficha.render(df, funding=funding if funding is not None else 0.0,
                     precio_vivo=precio_vivo, out_path=out,
                     tf=tf.upper(), activo=symbol, zonas=zonas, avizor=avizor)
    r["zonas"] = zonas
    return out, r


def _redactar(snap: dict, tipo: str) -> dict:
    if os.getenv("ANTHROPIC_API_KEY"):
        texto = redactor.redactar(snap, tipo)
        if not texto.get("_dry"):
            return texto
    return plantilla.redactar(snap, tipo)


def _escaner_koncorde() -> None:
    """Escáner Koncorde (1D) de la watchlist → Telegram."""
    print("· escaneando watchlist (Koncorde 1D) …")
    try:
        res = escaner.escanear(interval="1d")
        telegram.enviar(escaner.mensaje_tg(res, interval="1d"))
        print("✅ escáner enviado.")
    except Exception as e:  # noqa: BLE001 — el escáner es complemento
        print(f"  ⚠️  escáner Koncorde no enviado ({str(e)[:80]}).")


def _informe(tipo: str) -> None:
    print(f"· recogiendo datos para {tipo} …")
    snap = recoger(informe=tipo)
    tf = TF_FICHA.get(tipo, "1d")
    avz = snap.get("bloques", {}).get("avizor", {})
    avz = avz if isinstance(avz, dict) else {}
    funding = avz.get("funding")
    simbolos = ["BTCUSDT"] if tipo == "pulso_4h" else ["BTCUSDT", "ETHUSDT"]

    print("· renderizando ficha(s) …")
    fichas = []
    for i, sym in enumerate(simbolos):
        try:
            out, r = _render_ficha(sym, tf, funding if sym == "BTCUSDT" else None,
                                   avizor=avz if sym == "BTCUSDT" else None)
            fichas.append(out)
            if i == 0:  # la de BTC alimenta alertas/plantilla (nivel clave, sesgo, confluencia)
                snap.setdefault("bloques", {})["ficha"] = {
                    "nivel_clave": r["niveles"]["nivel_clave"], "sesgo": r["sesgo"], "rango": r["rango"]}
                snap["bloques"]["confluencia"] = {"zonas": r.get("zonas")}
        except Exception as e:  # noqa: BLE001 — la ficha es complemento
            print(f"  ⚠️  ficha {sym} no disponible ({str(e)[:60]})")
    ficha_btc = fichas[0] if fichas else None

    if tipo == "semanal":  # Compras Spot (Fib) solo en semanal
        snap.setdefault("bloques", {})["spot"] = _spot_fib("BTCUSDT")

    print("· redactando …")
    texto = _redactar(snap, tipo)
    fecha = dt.date.today().strftime("%d-%b-%Y")
    titulos = {"pulso_4h": "CARMON · Pulso 4H", "diario": "CARMON · Diario", "semanal": "CARMON · Semanal"}

    # El informe (texto + ficha BTC) se manda SIEMPRE primero → garantiza que llega.
    print("· enviando a Telegram …")
    telegram.enviar(texto.get("telegram") or texto["pdf"][:3500], imagen=ficha_btc)
    for extra in fichas[1:]:                    # ficha(s) adicionales (ETH) como imagen
        telegram.enviar("Ficha ETH · CARMON", imagen=extra)

    # El PDF es un extra: si el motor falla en el runner, no tumba el informe.
    try:
        out_pdf = str(DATA / f"{tipo}.pdf")
        pdf.a_pdf(titulos.get(tipo, "CARMON"), f"{fecha} · BTC/ETH", texto["pdf"], out_pdf, ficha_png=ficha_btc)
        telegram.enviar_documento(out_pdf, texto=titulos.get(tipo, "CARMON"))
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠️  PDF no generado ({str(e)[:80]}); el informe ya fue por texto + ficha.")
    print("✅ informe emitido.")

    if tipo == "diario":   # el escáner Koncorde de la watchlist acompaña al diario
        _escaner_koncorde()

    _estado_json(snap)     # refresca el JSON del dashboard reusando este snap


def _estado_json(snap: dict | None = None) -> None:
    """Escribe estado.json para el dashboard (reusa el snap si se pasa)."""
    try:
        ruta = str(DATA / "estado.json")
        estado_json.escribir(ruta, snap=snap)
        print(f"· estado.json actualizado → {ruta}")
    except Exception as e:  # noqa: BLE001 — el dashboard es complemento, no tumba el run
        print(f"  ⚠️  estado.json no generado ({str(e)[:80]})")


def main() -> None:
    tipo = sys.argv[1] if len(sys.argv) > 1 else "diario"
    if tipo not in TIPOS:
        raise SystemExit(f"tipo no válido: {tipo}. Usa uno de {TIPOS}.")
    if tipo == "alertas":
        print("· chequeo de alertas …")
        snap = recoger()
        ciclo_alertas(snap)
        _estado_json(snap)        # corrida horaria → refresca el dashboard
    elif tipo == "escaner":
        _escaner_koncorde()
    elif tipo == "estado":
        _estado_json()            # genera estado.json a demanda
    else:
        _informe(tipo)


if __name__ == "__main__":
    main()
