"""
Emisor de Telegram — lo que salta en el móvil. Robusto: nunca tumba el job.
Texto plano (sin parse_mode, que da 400 con markdown). Si falla la foto, manda
solo texto. Sin token → modo DRY (consola). En error, imprime la respuesta de
Telegram para poder depurar, pero NO lanza excepción.
"""
from __future__ import annotations
import os
import requests

_API = "https://api.telegram.org/bot{token}/{metodo}"


def _cfg():
    return os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")


def _limpiar(t: str) -> str:
    # texto plano: quitamos los asteriscos de markdown (no hay parse_mode)
    return (t or "").replace("**", "").replace("*", "")


def enviar(texto: str, imagen: str | None = None) -> bool:
    token, chat = _cfg()
    texto = _limpiar(texto)
    if not token or not chat:
        print("[DRY · Telegram] (llegaría al móvil):\n" + texto)
        if imagen:
            print(f"[DRY · Telegram] + imagen: {imagen}")
        return False
    try:
        if imagen:
            with open(imagen, "rb") as f:
                r = requests.post(_API.format(token=token, metodo="sendPhoto"),
                                  data={"chat_id": chat, "caption": texto[:1000]},
                                  files={"photo": f}, timeout=30)
            if r.ok:
                return True
            print(f"  ⚠️  sendPhoto {r.status_code}: {r.text[:200]}")
        # fallback: solo texto (o si no había imagen)
        r = requests.post(_API.format(token=token, metodo="sendMessage"),
                          data={"chat_id": chat, "text": texto[:4000],
                                "disable_web_page_preview": True}, timeout=30)
        if r.ok:
            return True
        print(f"  ⚠️  sendMessage {r.status_code}: {r.text[:200]}")
        return False
    except Exception as e:  # noqa: BLE001 — nunca tumbar el job por el envío
        print(f"  ⚠️  Telegram error: {e}")
        return False


def enviar_documento(ruta_pdf: str, texto: str = "") -> bool:
    token, chat = _cfg()
    if not token or not chat:
        print(f"[DRY · Telegram] (documento): {ruta_pdf}")
        return False
    try:
        with open(ruta_pdf, "rb") as f:
            r = requests.post(_API.format(token=token, metodo="sendDocument"),
                              data={"chat_id": chat, "caption": _limpiar(texto)[:1000]},
                              files={"document": f}, timeout=60)
        if not r.ok:
            print(f"  ⚠️  sendDocument {r.status_code}: {r.text[:200]}")
        return r.ok
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠️  Telegram doc error: {e}")
        return False
