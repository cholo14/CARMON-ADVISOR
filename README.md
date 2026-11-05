# CARMON Advisor

Sistema automatizado de informes de BTC — **recoge datos gratis → calcula indicadores → render de ficha → redacta con Claude → emite (Telegram + PDF)**.

> Ideas adaptadas con sello propio, nunca copiar literal. Todo gratis (salvo la Claude API). Pies de plomo.

## Flujo

```
fetchers/ → caché → indicadores (régimen, intermercado) → snapshot.json
snapshot + ficha (matplotlib) → redactor (Claude) → PDF (wkhtmltopdf) → Telegram
```

## Uso local

```bash
pip install -r requirements.txt
cp .env.example .env        # rellenar claves
python -m carmon.run_fetch                 # recoge datos → snapshot
python -m carmon.run diario                # emite un informe
python -m carmon.run alertas               # chequeo de alertas
python -m carmon.run_alertas --test        # (si existe) prueba DRY
```

## Informes

| Tipo | Cuándo (UTC) | Qué |
|---|---|---|
| `pulso_4h` | 00·04·08·12·16·20 | pulso al cierre de vela 4H |
| `alertas` | cada hora | push solo si cambia algo (modo activado) |
| `diario` | 13:00 | digest táctico |
| `semanal` | lunes 07:00 (9:00 ES) | estratégico (9 secciones) |

## Despliegue

Ver **DESPLIEGUE.md** (bot de Telegram + secretos + GitHub Actions).

## Fuentes (todas gratis)

precio binance.vision · on-chain BRK/bitview (sin clave) · macro FRED (sin clave)+Yahoo · dominancias CoinGecko · liquidez Binance depth · ETF Farside · **avizor Coinalyze** (única clave de datos).

## Claves (secretos, nunca en el repo)

`ANTHROPIC_API_KEY` · `COINALYZE_API_KEY` · `TELEGRAM_TOKEN` · `TELEGRAM_CHAT_ID`.
