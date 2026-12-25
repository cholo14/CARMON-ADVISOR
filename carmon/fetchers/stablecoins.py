"""Fetcher de OFERTA DE STABLECOINS (USDT+USDC) — CoinGecko (gratis, sin clave).

"Pólvora seca": si la oferta de stables crece, entra liquidez al sistema cripto;
si se contrae, se seca. Complementa la dominancia USDT (que es un %) con el
tamaño absoluto y su variación. Confluencia de FONDO, no vota ni invalida.
"""
from __future__ import annotations
import requests

from .. import load_config

_IDS = ["tether", "usd-coin"]


def _market_caps(coin_id: str, days: int = 30) -> list[float]:
    """Serie diaria de market cap (USD) de una stablecoin."""
    base = load_config()["endpoints"]["coingecko"]
    r = requests.get(f"{base}/coins/{coin_id}/market_chart",
                     params={"vs_currency": "usd", "days": days}, timeout=20)
    r.raise_for_status()
    caps = r.json().get("market_caps") or []
    return [float(p[1]) for p in caps if p and p[1]]


def _lectura(chg_7d):
    if not isinstance(chg_7d, (int, float)):
        return "—"
    if chg_7d > 0.005:
        return "Expandiéndose — entra pólvora seca (liquidez nueva) al sistema"
    if chg_7d < -0.005:
        return "Contrayéndose — sale liquidez del sistema"
    return "Plano — ni entra ni sale liquidez"


def fetch() -> dict:
    series = {}
    for cid in _IDS:
        try:
            series[cid] = _market_caps(cid)
        except Exception:  # noqa: BLE001
            series[cid] = []
    # Serie total diaria alineada por el mínimo de longitud disponible
    largos = [s for s in series.values() if s]
    if not largos:
        return {"_error": "sin datos de stablecoins"}
    n = min(len(s) for s in largos)
    total_serie = [sum(s[-n:][i] for s in largos) for i in range(n)]
    total = total_serie[-1]

    def _chg(dias):
        if len(total_serie) <= dias or not total_serie[-1 - dias]:
            return None
        return total_serie[-1] / total_serie[-1 - dias] - 1

    usdt = series.get("tether") or []
    usdc = series.get("usd-coin") or []
    chg_7d = _chg(7)
    return {
        "usdt": usdt[-1] if usdt else None,
        "usdc": usdc[-1] if usdc else None,
        "total": total,
        "chg_7d": chg_7d,
        "chg_30d": _chg(30),
        "serie": [round(x) for x in total_serie][-30:],
        "lectura": _lectura(chg_7d),
        "_fuente": "CoinGecko",
    }
