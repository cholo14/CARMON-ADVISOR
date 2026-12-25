"""
Orquestador de DATOS — recoge → caché → indicadores → data/snapshot.json
Degrada sin romper: un bloque que falla se marca _error y el run sigue (filosofía MVP).

  python -m carmon.run_fetch
  python -m carmon.run_fetch --onchain-manual 1.03,1.12
"""
from __future__ import annotations
import argparse
import datetime as dt
import json

from . import DATA, load_config
from .cache import obtener
from .fetchers import precio, avizor, onchain, etf, macro, dominancias, liquidez, sentimiento, opciones, atas_binance, tecnico_mtf, calendario, stablecoins
from .indicadores import regimen as regimen_mod
from .indicadores import intermercado as intermercado_mod
from .indicadores import koncorde as koncorde_mod


def recoger(forzar: bool = False, onchain_manual: tuple[float, float] | None = None,
            informe: str = "diario") -> dict:
    cfg = load_config()
    snap = {"generado": dt.datetime.utcnow().isoformat() + "Z", "activo": cfg["activo_principal"], "bloques": {}}

    velas = obtener("precio_btc_1d", "rapido", precio.fetch, forzar=forzar)
    cierres = precio.cierres(velas)
    medias = regimen_mod._medias_pack(cierres)
    snap["bloques"]["medias"] = medias

    try:
        snap["bloques"]["koncorde"] = koncorde_mod.paquete(precio.a_dataframe(velas))
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["koncorde"] = {"_error": str(e)[:120]}

    try:
        velas_1w = obtener("precio_btc_1w", "lento", lambda: precio.fetch(interval="1w"), forzar=forzar)
        snap["bloques"]["koncorde_1w"] = koncorde_mod.paquete(precio.a_dataframe(velas_1w))
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["koncorde_1w"] = {"_error": str(e)[:120]}

    try:   # Capa Molina: opciones Deribit (max pain / put-call / muros)
        snap["bloques"]["opciones"] = obtener("opciones", "medio",
                                              lambda: opciones.fetch(precio_actual=medias["precio"]), forzar=forzar)
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["opciones"] = {"_error": str(e)[:120]}

    try:   # ATAS (Binance, 1 exchange) — complemento del avizor (CVD spot vs futs)
        snap["bloques"]["atas"] = obtener("atas", "rapido",
                                          lambda: atas_binance.fetch(informe=informe), forzar=forzar)
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["atas"] = {"_error": str(e)[:120]}

    try:   # Técnico/MAGO/Bitman multi-TF (AO/ADX/SQZ/BBWP/ML RSI + Koncorde) sin capturas
        snap["bloques"]["tecnico_mtf"] = obtener("tecnico_mtf", "lento",
                                                 lambda: tecnico_mtf.fetch(), forzar=forzar)
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["tecnico_mtf"] = {"_error": str(e)[:120]}

    try:   # Calendario macro + cripto (próximos catalizadores + backtest "qué pasó")
        velas_d = obtener("precio_btc_1d_cal", "lento", lambda: precio.fetch(interval="1d", limit=70), forzar=forzar)
        closes = {dt.datetime.utcfromtimestamp(x["t"] / 1000).date().isoformat(): x["close"] for x in velas_d}
        snap["bloques"]["calendario"] = calendario.fetch(closes=closes)
        snap["bloques"]["precio_serie"] = {"velas": [[round(x["open"], 1), round(x["high"], 1), round(x["low"], 1), round(x["close"], 1)] for x in velas_d][-45:]}
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["calendario"] = {"_error": str(e)[:120]}

    if onchain_manual:
        oc = onchain.manual(*onchain_manual)
    else:
        try:
            oc = obtener("onchain", "lento", lambda: onchain.fetch(precio_actual=medias["precio"]), forzar=forzar)
        except Exception as e:  # noqa: BLE001
            oc = {"_error": str(e)[:120]}
    snap["bloques"]["onchain"] = oc

    snap["bloques"]["regimen"] = regimen_mod.evaluar(medias, oc.get("young_mvrv_7d"), oc.get("lth_sopr_7d"))

    for nombre, mod, vel in [("avizor", avizor, "rapido"), ("etf", etf, "lento"), ("macro", macro, "medio"),
                             ("dominancias", dominancias, "medio"), ("liquidez", liquidez, "rapido"),
                             ("sentimiento", sentimiento, "medio"), ("stablecoins", stablecoins, "medio")]:
        try:
            fn = (lambda: avizor.fetch(informe=informe)) if nombre == "avizor" else mod.fetch
            snap["bloques"][nombre] = obtener(nombre, vel, fn, forzar=forzar)
        except Exception as e:  # noqa: BLE001
            snap["bloques"][nombre] = {"_error": str(e)[:120]}

    try:
        import pandas as pd
        yh = snap["bloques"].get("macro", {}).get("yahoo", {})
        def _s(pares):
            if not pares:
                return None
            return pd.Series([p[1] for p in pares], index=pd.to_datetime([p[0] for p in pares], unit="ms"))
        inter = intermercado_mod.paquete(cierres, sp500=_s(yh.get("sp500")), nasdaq=_s(yh.get("nasdaq")))
        rb = intermercado_mod.reloj_oro_btc(cierres, _s(yh.get("oro")))   # capa Molina
        if rb:
            inter["oro_btc"] = rb
        snap["bloques"]["intermercado"] = inter
    except Exception as e:  # noqa: BLE001
        snap["bloques"]["intermercado"] = {"_error": str(e)[:120]}

    (DATA / "snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    return snap


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--forzar", action="store_true")
    ap.add_argument("--onchain-manual", type=str, default=None)
    args = ap.parse_args()
    manual = tuple(float(x) for x in args.onchain_manual.split(",")) if args.onchain_manual else None
    snap = recoger(forzar=args.forzar, onchain_manual=manual)
    r = snap["bloques"]["regimen"]
    print(f"BTC ${snap['bloques']['medias']['precio']:,.0f} · RÉGIMEN {r['estado']} ({r['cumplidas']}/6)")


if __name__ == "__main__":
    main()
