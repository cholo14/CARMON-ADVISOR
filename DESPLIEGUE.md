# Despliegue CARMON Advisor — checklist

> De "repo en local" a "informes llegando al móvil". ~30-40 min. Todo gratis salvo el coste de la Claude API (unos céntimos por informe).

---

## 0. Antes de empezar — ten a mano

- Clave **Coinalyze** (ya la tienes).
- Clave **Anthropic** (`ANTHROPIC_API_KEY`) — console.anthropic.com → API keys.
- Cuenta de **GitHub** y de **Telegram**.

---

## 1. El bot de Telegram (saca TOKEN + CHAT_ID)

1. En Telegram, abre **@BotFather** → `/newbot` → nombre y usuario → te da el **TOKEN** (algo como `8123...:AAE...`). Guárdalo.
2. Crea un **canal o grupo privado** (p. ej. "CARMON Avisos") y **añade tu bot** como administrador.
3. Saca el **CHAT_ID**:
   - Manda un mensaje cualquiera al canal/grupo.
   - Abre en el navegador: `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
   - Busca `"chat":{"id":-100...}` → ese número (con el signo) es tu **CHAT_ID**.

---

## 2. El repo en GitHub

1. Crea un repo **privado** en GitHub llamado `carmon-advisor`.
2. Sube el contenido del repo (el zip reensamblado: v8 + `pdf.py` + `run.py` + `.github/`).
   - Por web: "Add file → Upload files" y arrastra todo. O por git si lo tienes montado.

---

## 3. Los secretos (NUNCA van en el código)

En el repo → **Settings → Secrets and variables → Actions → New repository secret**. Crea estos cuatro:

| Nombre | Valor |
|---|---|
| `ANTHROPIC_API_KEY` | tu clave de Anthropic |
| `COINALYZE_API_KEY` | tu clave de Coinalyze |
| `TELEGRAM_TOKEN` | el token del bot |
| `TELEGRAM_CHAT_ID` | el id del canal/grupo |

*(FRED y BRK no necesitan clave.)*

---

## 4. Primer disparo manual (dry run)

1. Repo → pestaña **Actions** → si pide activarlas, acéptalo.
2. Workflow **"CARMON informes"** → **Run workflow** → `tipo: diario` → Run.
3. Mira el log. Al terminar, **comprueba tu Telegram**: debe llegar el texto + el PDF + la ficha.
4. Repite con `tipo: pulso_4h` y `tipo: alertas` para probar los tres.

**Si algo falla:** el log dice qué bloque. Lo más probable la primera vez:
- Un fetcher que da error de red/clave → el informe sale igual con ese dato en "s/d".
- **Confirmar la unidad del funding de Bitunix** (hoy devolvió 0.01 → ¿1.0% o 0.01%?). Un vistazo rápido a la ficha emitida lo dice.

---

## 5. Dejarlo vivo → arranca la prueba de 15 días

Una vez el disparo manual llega bien al móvil, **no hay que hacer nada más**: los crons ya están en el workflow y corren solos:

- **Pulso 4H** → 00·04·08·12·16·20 UTC (al cierre de vela).
- **Alertas** → cada hora (solo salta si cambia algo).
- **Diario** → 13:00 UTC.
- **Semanal** → lunes 9:00 España *(ojo: cambiar el cron a `0 8 * * 1` en invierno/CET)*.

Marca la fecha de inicio y a los 15 días → revisión: ¿el sistema sostiene solo? → decisión sobre la VIP.

---

## Notas

- **Coste Claude API:** las alertas NO llaman a Claude (gratis). Solo el pulso/diario/semanal redactan; el pulso usa modelo ligero. Calcula unos pocos €/mes.
- **Estado entre ejecuciones** (confirmación de régimen de 3 días, dedup de alertas): se guarda con la caché de Actions (best-effort). Si se pierde, se rehace solo en pocos días.
- **Para parar todo:** desactiva el workflow en Actions, o borra los crons del `.github/workflows/informes.yml`.
