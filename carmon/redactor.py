"""
Redactor CARMON (Fase 2) — snapshot → TEXTO del informe en voz CARMON (Claude API).
Devuelve PDF (largo) + TELEGRAM (corto). Sin ANTHROPIC_API_KEY → modo DRY (devuelve el prompt).
"""
from __future__ import annotations
import os
import json
import datetime as dt

from . import load_config

SYSTEM = """Eres el redactor de CARMON, un sistema propio de análisis de Bitcoin. Escribes en español de España, para un trader disciplinado (mote CARMON). Tu trabajo: convertir un paquete de DATOS en un informe claro, escaneable en móvil, con voz propia.

VOZ CARMON (innegociable):
- Disciplinada y anti-FOMO. Describe lo que hay, NO predice. "Orienta, no ejecuta".
- Cada afirmación va clavada a UN número del paquete de datos. Ninguna frase flota sin dato.
- Muestras las DOS caras (caso alcista Y bear-check); no te casas con ninguna.
- Marcas ZONAS (gatillo/soporte/invalidación), no das órdenes de entrada.
- Cero apalancamiento como disciplina. Tono de cabeza fría, sin hype ni urgencia.

REGLAS DURAS:
- NUNCA inventes cifras. Usa SOLO los números del paquete de datos. Si un dato falta o viene como pendiente/error, escribe "s/d" y sigue; nunca lo rellenes de memoria.
- No des asesoramiento financiero personalizado. Cierra SIEMPRE con: "Orienta, no ejecuta · no es asesoramiento financiero."
- Formato Markdown, tablas cuando ayuden, cada bloque con su línea de lectura en cursiva.

SALIDA: devuelve EXACTAMENTE dos secciones separadas por las marcas:
<<<PDF>>>
(el informe completo en markdown)
<<<TELEGRAM>>>
(la versión corta para el push al móvil)
No escribas nada fuera de esas dos secciones."""

ESTRUCTURAS = {
    "diario": """INFORME DIARIO (digest táctico). PDF: cabecera (fecha · régimen) · mercado (precio BTC/ETH, %24h, dominancias) · derivados/avizor (funding, OI, sesgo) · on-chain en 2-3 líneas · niveles clave (gatillo/soporte/invalidación) · lectura rápida (3-4 bullets). TELEGRAM: 5-6 líneas.""",
    "semanal": """INFORME SEMANAL (estratégico, 9 secciones). PDF en orden: 0) Las 3 preguntas del inversor · 1) Lo esencial en un minuto · 2) Régimen + 6 condiciones (scorecard X/6) · 3) Qué ha cambiado (tabla de deltas del flujo) · 4) On-chain de fondo (BTC vs ETH) · 5) Macro & intermercado · 6) Arquitectura de precios (matriz de niveles) · 7) Objetivos + bear-check · 8) Plan (cartera ciclo vs bolsa corto) · 9) Control (doble panel entrar/proteger + 7 puntos de control + prueba de la semana + directriz). TELEGRAM (versión MÍNIMA): solo las 3 preguntas + niveles clave + directriz.""",
    "pulso_4h": """PULSO 4H (lean). PDF breve: precio + vela 4H · avizor (funding/OI/sesgo horario) · nivel más cercano · 1-2 líneas de lectura. TELEGRAM: 3-4 líneas.""",
}


def _formatear(snap: dict) -> str:
    b = snap.get("bloques", {})
    partes = [f"GENERADO: {snap.get('generado', '?')}", f"ACTIVO: {snap.get('activo', 'BTCUSDT')}"]
    for nombre, bloque in b.items():
        if isinstance(bloque, dict) and (bloque.get("_pendiente") or bloque.get("_error")):
            partes.append(f"[{nombre.upper()}]: s/d ({bloque.get('_motivo') or bloque.get('_error')})")
        else:
            partes.append(f"[{nombre.upper()}]: {json.dumps(bloque, ensure_ascii=False, default=str)}")
    return "\n".join(partes)


def construir_prompt(snap: dict, tipo: str):
    estr = ESTRUCTURAS.get(tipo, ESTRUCTURAS["diario"])
    fecha = dt.date.today().strftime("%d-%b-%Y")
    user = (f"TIPO DE INFORME: {tipo}\nFECHA: {fecha}\n\nESTRUCTURA A SEGUIR:\n{estr}\n\n"
            f"PAQUETE DE DATOS (única fuente de cifras permitida):\n{_formatear(snap)}")
    return SYSTEM, user


def _parsear(texto: str) -> dict:
    pdf, tg = texto, ""
    if "<<<TELEGRAM>>>" in texto:
        pdf, tg = texto.split("<<<TELEGRAM>>>", 1)
    return {"pdf": pdf.replace("<<<PDF>>>", "").strip(), "telegram": tg.strip()}


def redactar(snap: dict, tipo: str, modelo: str | None = None) -> dict:
    cfg = load_config()["redactor"]
    system, user = construir_prompt(snap, tipo)
    if not os.getenv("ANTHROPIC_API_KEY"):
        return {"_dry": True, "system": system, "user": user}
    import anthropic
    client = anthropic.Anthropic()
    modelo = modelo or cfg["modelos"].get(tipo, cfg["modelos"]["diario"])
    resp = client.messages.create(model=modelo, max_tokens=cfg["max_tokens"], temperature=cfg["temperatura"],
                                  system=system, messages=[{"role": "user", "content": user}])
    return {**_parsear(resp.content[0].text), "modelo": modelo}
