"""
Orquestador CARMON (Fase 3) — el punto de entrada que cada cron de GitHub Actions ejecuta.

  python -m carmon.run pulso_4h     # pulso 4H (al cierre de vela)
  python -m carmon.run diario       # digest diario (13:00 UTC)
  python -m carmon.run semanal      # semanal estratégico (lunes 9:00 ES)
  python -m carmon.run alertas      # chequeo horario (push solo si hay trigger)

Flujo de un informe: recoge datos → snapshot → render de ficha BTC → redacta (Claude)
→ ensambla PDF → envía por Telegram (texto corto + PDF + imagen de la ficha).
El de alertas NO llama a Claude: solo mira el snapshot y hace saltar el móvil si cambia algo.

Degrada sin romper: si un bloque falta, el redactor lo marca "s/d"; si Telegram no está
configurado, cae a modo DRY (consola). Pensado para correr en el runner (red abierta).
"""
from __future__ import annotations
import sys
import datetime as dt

from . import DATA
from .run_fetch import recoger
from .fetchers import precio
from . import ficha, redactor, pdf
from . import alertas as A
from .run_alertas import ciclo as ciclo_alertas
from .notificador import telegram

TIPOS = ("pulso_4h", "diario", "semanal", "alertas")


def _ficha_btc(snap: dict, tf: str = "4h") -> str | None:
    """Renderiza la ficha de BTC al TF pedido. Funding desde el avizor (Coinalyze)."""
    try:
        velas = precio.fetch(interval=tf, limit=400)
        df = precio.a_dataframe(velas)
        avz = snap.get("bloques", {}).get("avizor", {})
        funding = avz.get("funding") if isinstance(avz, dict) else None
        precio_vivo = float(df["close"].iloc[-1])
        out = str(DATA / f"ficha-btc-{tf}.png")
        ficha.render(df, funding=funding if funding is not None else 0.0,
                     precio_vivo=precio_vivo, out_path=out, tf=tf.upper())
        return out
    except Exception as e:  # noqa: BLE001 — la ficha es complemento, no debe tumbar el informe
        print(f"  ⚠️  ficha no disponible ({str(e)[:70]})")
        return None


def _informe(tipo: str) -> None:
    print(f"· recogiendo datos para {tipo} …")
    snap = recoger()

    tf = "4h" if tipo == "pulso_4h" else "1d"
    print("· renderizando ficha …")
    ficha_png = _ficha_btc(snap, tf)

    print("· redactando (Claude) …")
    texto = redactor.redactar(snap, tipo)
    if texto.get("_dry"):
        print("  ⚠️  sin ANTHROPIC_API_KEY — no se redactó (modo DRY).")
        return

    fecha = dt.date.today().strftime("%d-%b-%Y")
    titulos = {"pulso_4h": "CARMON · Pulso 4H", "diario": "CARMON · Diario",
               "semanal": "CARMON · Semanal"}
    out_pdf = str(DATA / f"{tipo}.pdf")
    pdf.a_pdf(titulos.get(tipo, "CARMON"), f"{fecha} · BTCUSDT",
              texto["pdf"], out_pdf, ficha_png=ficha_png)

    print("· enviando a Telegram …")
    telegram.enviar(texto.get("telegram") or texto["pdf"][:800], imagen=ficha_png)
    telegram.enviar_documento(out_pdf, texto=titulos.get(tipo, "CARMON"))
    print("✅ informe emitido.")


def main() -> None:
    tipo = sys.argv[1] if len(sys.argv) > 1 else "diario"
    if tipo not in TIPOS:
        raise SystemExit(f"tipo no válido: {tipo}. Usa uno de {TIPOS}.")
    if tipo == "alertas":
        print("· chequeo de alertas …")
        snap = recoger()
        ciclo_alertas(snap)
    else:
        _informe(tipo)


if __name__ == "__main__":
    main()
