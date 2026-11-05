"""Runner de ALERTAS — chequeo horario que hace saltar el móvil (lee snapshot → triggers → Telegram)."""
from __future__ import annotations
import json

from . import DATA
from . import alertas as A
from .notificador import telegram


def ciclo(snap: dict) -> None:
    msg = A.resumen(A.evaluar(snap))
    if msg:
        telegram.enviar(msg)
    else:
        print("· sin alertas.")


def main() -> None:
    p = DATA / "snapshot.json"
    if not p.exists():
        raise SystemExit("No hay snapshot. Corre antes `python -m carmon.run_fetch`.")
    ciclo(json.loads(p.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
