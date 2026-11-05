"""Caché por velocidad de refresco (JSON). Degrada a la última copia buena si falla el fetch."""
from __future__ import annotations
import json
import time
from pathlib import Path
from typing import Any, Callable

from . import DATA, load_config

_CACHE_DIR = DATA / "cache"
_CACHE_DIR.mkdir(exist_ok=True)


def _path(clave: str) -> Path:
    return _CACHE_DIR / f"{clave}.json"


def leer(clave: str) -> dict | None:
    p = _path(clave)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def escribir(clave: str, data: Any) -> None:
    _path(clave).write_text(json.dumps({"ts": time.time(), "data": data},
                                       ensure_ascii=False, indent=2), encoding="utf-8")


def fresco(clave: str, velocidad: str) -> bool:
    e = leer(clave)
    if not e:
        return False
    return (time.time() - e["ts"]) < load_config()["cache_ttl"].get(velocidad, 0)


def obtener(clave: str, velocidad: str, fetch_fn: Callable[[], Any], forzar: bool = False) -> Any:
    if not forzar and fresco(clave, velocidad):
        return leer(clave)["data"]
    try:
        data = fetch_fn()
        escribir(clave, data)
        return data
    except Exception as e:  # noqa: BLE001
        ent = leer(clave)
        if ent is not None:
            print(f"  ⚠️  {clave}: fallo ({e}); uso caché stale.")
            return ent["data"]
        raise
