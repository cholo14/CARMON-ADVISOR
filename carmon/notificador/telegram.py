"""Emisor de Telegram — esto es lo que salta en el móvil. Sin token → modo DRY (consola)."""
from __future__ import annotations
import os
import requests

_API = "https://api.telegram.org/bot{token}/{metodo}"


def _cfg():
    return os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")


def enviar(texto: str, imagen: str | None = None) -> bool:
    token, chat = _cfg()
    if not token or not chat:
        print("[DRY · Telegram] (llegaría al móvil):\n" + texto)
        if imagen:
            print(f"[DRY · Telegram] + imagen: {imagen}")
        return False
    if imagen:
        with open(imagen, "rb") as f:
            r = requests.post(_API.format(token=token, metodo="sendPhoto"),
                              data={"chat_id": chat, "caption": texto[:1000], "parse_mode": "HTML"},
                              files={"photo": f}, timeout=30)
    else:
        r = requests.post(_API.format(token=token, metodo="sendMessage"),
                          data={"chat_id": chat, "text": texto, "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=30)
    r.raise_for_status()
    return True


def enviar_documento(ruta_pdf: str, texto: str = "") -> bool:
    token, chat = _cfg()
    if not token or not chat:
        print(f"[DRY · Telegram] (documento): {ruta_pdf}")
        return False
    with open(ruta_pdf, "rb") as f:
        r = requests.post(_API.format(token=token, metodo="sendDocument"),
                          data={"chat_id": chat, "caption": texto, "parse_mode": "HTML"},
                          files={"document": f}, timeout=60)
    r.raise_for_status()
    return True
