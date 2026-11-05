"""
Ensamblado PDF CARMON — junta el texto del redactor + la ficha en un PDF negro-dorado.

Markdown (del redactor) → HTML con plantilla negro-dorado + ficha embebida → PDF
vía wkhtmltopdf (pdfkit). Paleta del dashboard. Una cara por informe (diario/pulso);
el semanal pagina solo por el flujo del HTML.
"""
from __future__ import annotations
import base64
import markdown
import pdfkit

CSS = """
@page { size: A4; margin: 14mm 12mm; }
* { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; }
body { background:#0b0b0d; color:#e8e6df; font-size:11pt; line-height:1.5; }
h1 { color:#e8b923; font-size:19pt; margin:0 0 2px 0; }
h2 { color:#e8b923; font-size:13pt; border-bottom:1px solid #24242b; padding-bottom:3px; margin:16px 0 6px; }
h3 { color:#e8b923; font-size:11pt; margin:12px 0 4px; }
.sub { color:#8a8780; font-size:10pt; margin-bottom:10px; }
em { color:#8a8780; font-style:italic; }
strong { color:#fff; }
table { width:100%; border-collapse:collapse; margin:6px 0; font-size:10pt; }
th { color:#8a8780; text-align:left; border-bottom:1px solid #24242b; padding:4px 6px; font-weight:600; }
td { padding:4px 6px; border-bottom:1px solid #16161a; }
ul { margin:4px 0; padding-left:18px; }
.ficha { width:100%; border:1px solid #24242b; border-radius:6px; margin:10px 0; }
.pie { color:#8a8780; font-size:8.5pt; font-style:italic; border-top:1px solid #24242b; margin-top:16px; padding-top:6px; }
hr { border:none; border-top:1px solid #24242b; margin:12px 0; }
"""


def _img_b64(path: str) -> str:
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def construir_html(titulo: str, subtitulo: str, cuerpo_md: str,
                   ficha_png: str | None = None) -> str:
    cuerpo = markdown.markdown(cuerpo_md, extensions=["tables", "sane_lists"])
    ficha = f'<img class="ficha" src="{_img_b64(ficha_png)}"/>' if ficha_png else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head>
<body><h1>{titulo}</h1><div class="sub">{subtitulo}</div>{ficha}{cuerpo}
<div class="pie">Orienta, no ejecuta · describe lo que hay, no predice · no es asesoramiento financiero.</div>
</body></html>"""


def a_pdf(titulo: str, subtitulo: str, cuerpo_md: str, out_path: str,
          ficha_png: str | None = None) -> str:
    html = construir_html(titulo, subtitulo, cuerpo_md, ficha_png)
    opts = {"encoding": "UTF-8", "enable-local-file-access": None,
            "background": None, "quiet": ""}
    pdfkit.from_string(html, out_path, options=opts)
    return out_path
