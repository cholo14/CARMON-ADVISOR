"""
Orquestador CARMON (Fase 3) — punto de entrada que cada cron de GitHub Actions ejecuta.

  python -m carmon.run pulso_4h | diario | semanal | alertas

Flujo de un informe: recoge datos → snapshot → ficha BTC → redacta → PDF → Telegram.
Redacción: si hay ANTHROPIC_API_KEY usa Claude (voz completa); si no, el redactor
LOCAL de plantillas (gratis). Las alertas no redactan: solo miran el snapshot.
"""
from __future__ import annotations
import os
import sys
import datetime as dt

from . import DATA
from .run_fetch import recoger
from .fetchers import precio
from . import ficha, redactor, plantilla, pdf
from .run_alertas import ciclo as ciclo_alertas
from .notificador import telegram

TIPOS = ("pulso_4h", "diario", "semanal", "alertas")


def _ficha_btc(snap: dict, tf: str = "4h") -> str | None:
    """Renderiza la ficha BTC e inyecta su resumen (nivel clave/sesgo/rango) en el snapshot."""
    try:
        velas = precio.fetch(interval=tf, limit=400)
        df = precio.a_dataframe(velas)
        avz = snap.get("bloques", {}).get("avizor", {})
        funding = avz.get("funding") if isinstance(avz, dict) else None
        out = str(DATA / f"ficha-btc-{tf}.png")
        r = ficha.render(df, funding=funding if funding is not None else 0.0,
                         precio_vivo=float(df["close"].iloc[-1]), out_path=out, tf=tf.upper())
        snap.setdefault("bloques", {})["ficha"] = {
            "nivel_clave": r["niveles"]["nivel_clave"], "sesgo": r["sesgo"], "rango": r["rango"]}
        return out
    except Exception as e:  # noqa: BLE001 — la ficha es complemento, no tumba el informe
        print(f"  ⚠️  ficha no disponible ({str(e)[:70]})")
        return None


def _redactar(snap: dict, tipo: str) -> dict:
    """Con clave → Claude; sin clave → plantillas locales (gratis)."""
    if os.getenv("ANTHROPIC_API_KEY"):
        texto = redactor.redactar(snap, tipo)
        if not texto.get("_dry"):
            return texto
    return plantilla.redactar(snap, tipo)


def _informe(tipo: str) -> None:
    print(f"· recogiendo datos para {tipo} …")
    snap = recoger()
    tf = "4h" if tipo == "pulso_4h" else "1d"
    print("· renderizando ficha …")
    ficha_png = _ficha_btc(snap, tf)
    print("· redactando …")
    texto = _redactar(snap, tipo)

    fecha = dt.date.today().strftime("%d-%b-%Y")
    titulos = {"pulso_4h": "CARMON · Pulso 4H", "diario": "CARMON · Diario", "semanal": "CARMON · Semanal"}

    # El informe (texto + ficha) se manda SIEMPRE primero → garantiza que llega al móvil.
    print("· enviando a Telegram …")
    telegram.enviar(texto.get("telegram") or texto["pdf"][:3500], imagen=ficha_png)

    # El PDF es un extra: si el motor falla en el runner, no tumba el informe.
    try:
        out_pdf = str(DATA / f"{tipo}.pdf")
        pdf.a_pdf(titulos.get(tipo, "CARMON"), f"{fecha} · BTCUSDT", texto["pdf"], out_pdf, ficha_png=ficha_png)
        telegram.enviar_documento(out_pdf, texto=titulos.get(tipo, "CARMON"))
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠️  PDF no generado ({str(e)[:80]}); el informe ya fue por texto + ficha.")
    print("✅ informe emitido.")


def main() -> None:
    tipo = sys.argv[1] if len(sys.argv) > 1 else "diario"
    if tipo not in TIPOS:
        raise SystemExit(f"tipo no válido: {tipo}. Usa uno de {TIPOS}.")
    if tipo == "alertas":
        print("· chequeo de alertas …")
        ciclo_alertas(recoger())
    else:
        _informe(tipo)


if __name__ == "__main__":
    main()
