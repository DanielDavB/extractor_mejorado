import os
import re
import glob
import fitz  # PyMuPDF
import matplotlib.pyplot as plt
from PyPDF2 import PdfReader, PdfWriter
from reportlab.platypus import (
    SimpleDocTemplate, Spacer, Table, TableStyle, Paragraph,
    PageBreak, Image as RLImage
)
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors

# ---------- UTILIDADES ----------
def extract_text_from_pdf(pdf_path):
    reader = PdfReader(pdf_path)
    return "\n".join([p.extract_text() or "" for p in reader.pages])

def safe_search(texto, patron, flags=0):
    m = re.search(patron, texto, flags)
    return m.group(1).strip() if m else "NO ENCONTRADO"

def extraer_datos_acamado(text):
    """
    Devuelve un dict con:
      ubicacion, responsable, fecha, cultivo, area_total_ha, etapa, analisis,
      tabla_acamado -> lista de tuplas (nivel, pct, ha),
      lodging_pct
    """

    datos = {}

    # Ubicación, Responsable, Fecha
    datos["ubicacion"]   = safe_search(text, r"(Alto de Barajas)")
    datos["responsable"] = safe_search(text, r"(Isaac Alejandro)")
    datos["fecha"]       = safe_search(text, r"(\d{2}-\d{2}-\d{4})")

    # Cultivo: detectar aunque esté pegado a otro texto
    datos["cultivo"] = safe_search(
        text,
        r"Crop:\s*(?:Total\s*area\s*LODGING\s*STRESS:\s*)?(?:Field\s*area:\s*)?([A-Za-z]+)",
        flags=re.IGNORECASE
    )

    # Saneo: si viene pegado a "PLANT..." u otra racha en MAYÚSCULAS, córtalo
    if datos["cultivo"] != "NO ENCONTRADO":
        # corta cualquier bloque de 2+ mayúsculas contiguas y lo que siga
        datos["cultivo"] = re.sub(r"[A-Z]{2,}.*$", "", datos["cultivo"]).strip()
        # por si queda algún sufijo raro no alfabético
        datos["cultivo"] = re.sub(r"[^A-Za-z]+$", "", datos["cultivo"]).strip()

    # Área total: “2.91 Hectare” o similar
    datos["area_total_ha"] = safe_search(text, r"([0-9]+\.[0-9]+)\s*Hectare")

    # Etapa (Growing stage: L4)
    etapa = safe_search(
        text,
        r"([Ll]\d)\s*[\r\n\s]*Growing\s*stage\s*:"
    )
    if etapa == "NO ENCONTRADO":
        # fallback por si alguna vez viene después del colon
        etapa = safe_search(text, r"Growing\s*stage\s*:\s*([Ll]\d)")
    datos["etapa"] = etapa.upper() if etapa != "NO ENCONTRADO" else etapa

    # Nombre del análisis
    analisis = safe_search(text, r"(Acamado\s*-\s*.*?)-\s*[Ll]\d\s*Growing\s*stage:", flags=re.DOTALL)
    if analisis == "NO ENCONTRADO":
        analisis = safe_search(text, r"(Acamado\s*-\s*.*?)-\s*Analysis\s*name:", flags=re.DOTALL)
    datos["analisis"] = analisis

    # Tabla de Acamado: "Fine 43.99% 1.28" / "Lodging 56.01% 1.63"
    patron_filas = r"(Fine|Lodging)\s+([\d.]+)%\s+([\d.]+)"
    filas = re.findall(patron_filas, text, flags=re.IGNORECASE)

    # Normalización
    normalizar = {
        "fine": "Sin Acamado",
        "lodging": "Acamado"
    }
    tabla_acamado = []
    for nivel, pct, ha in filas:
        tabla_acamado.append((normalizar.get(nivel.lower(), nivel), float(pct), float(ha)))

    # Garantiza que ambas filas existan
    niveles_canon = ["Sin Acamado", "Acamado"]
    presentes = {n for (n, _, _) in tabla_acamado}
    for n in niveles_canon:
        if n not in presentes:
            tabla_acamado.append((n, 0.0, 0.0))

    # Ordena
    tabla_acamado.sort(key=lambda x: niveles_canon.index(x[0]))
    datos["tabla_acamado"] = tabla_acamado

    # Porcentaje de Lodging
    lodging_pct = next((pct for nivel, pct, _ in tabla_acamado if nivel == "Acamado"), 0.0)
    datos["lodging_pct"] = lodging_pct

    return datos
    return datos





def tabla_acamado_coloreada(datos):
    styles = getSampleStyleSheet()
    estilo = styles["Normal"]

    colores_map = {
        "Sin Acamado": "#00B050",  # verde
        "Acamado": "#FF4C4C"       # rojo
    }

    tabla = [["Nivel", "%", "Hectáreas"]]
    for nivel, pct, ha in datos["tabla_acamado"]:
        color_hex = colores_map.get(nivel, "#888888")
        html = f'<font color="{color_hex}">●</font> {nivel}'
        tabla.append([Paragraph(html, estilo), f"{pct:.2f}%", f"{ha:.2f}"])

    t = Table(tabla, colWidths=[80*mm, 30*mm, 30*mm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#00476C")),
        ('TEXTCOLOR',   (0, 0), (-1, 0), colors.white),
        ('FONTNAME',    (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ALIGN',       (1, 1), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    return t

# ---------- GRÁFICO ----------
def generar_grafico_pastel_acamado(tabla_acamado, salida="grafico_acamado.png"):
    etiquetas = [n for (n, _, _) in tabla_acamado]
    valores   = [pct for (_, pct, _) in tabla_acamado]
    colores   = ['#00B050', '#FF4C4C']  # verde, rojo

    fig, ax = plt.subplots(figsize=(5.0, 5.0))
    wedges, texts, autotexts = ax.pie(
        valores,
        labels=etiquetas,
        colors=colores,
        autopct='%1.1f%%',
        startangle=90,
        labeldistance=1.08,   # un poco más cerca del pastel
        pctdistance=0.75      # porcentajes más adentro
    )

    ax.axis('equal')          # círculo perfecto
    plt.tight_layout(pad=1.2) # margen interno

    # 👇 evita que se recorten las etiquetas al guardar
    plt.savefig(salida, dpi=150, bbox_inches='tight', pad_inches=0.25)
    plt.close(fig)
    return salida


# ---------- EXTRACCIÓN IMAGEN ----------
def extraer_imagen_por_indice(pdf_path, page_index=-1, image_index=-1, output_path="imagen_acamado.png"):
    doc = fitz.open(pdf_path)
    page = doc[page_index]
    images = page.get_images(full=True)
    xref = images[image_index][0]
    pix = fitz.Pixmap(doc, xref)
    if pix.n > 4:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    pix.save(output_path)
    return output_path

# ---------- PDF ----------
def generar_pdf_acamado(datos, grafico_path, imagen_path, salida_pdf="temp_acamado.pdf"):
    doc = SimpleDocTemplate(salida_pdf, pagesize=A4, rightMargin=50, leftMargin=50, topMargin=60, bottomMargin=50)
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    bold = styles["Heading2"]

    story = []
    story.append(Paragraph("<b>Informe de Acamado</b>", styles["Title"]))
    story.append(Spacer(1, 6))

    for k, v in [
        ("Análisis", datos.get("analisis")),
        ("Ubicación", datos.get("ubicacion")),
        ("Responsable", datos.get("responsable")),
        ("Fecha", datos.get("fecha")),
        ("Cultivo", datos.get("cultivo")),
        ("Etapa", datos.get("etapa")),
        ("Área total", f"{datos.get('area_total_ha')} ha"),
    ]:
        story.append(Paragraph(f"<b>{k}:</b> {v}", normal))
        story.append(Spacer(1, 6))

    story.append(Spacer(1, 12))
    story.append(Paragraph("<b>Tabla de Acamado</b>", bold))
    story.append(Spacer(1, 8))
    story.append(tabla_acamado_coloreada(datos))
    story.append(Spacer(1, 14))

    story.append(Paragraph("<b>Distribución de Acamado</b>", bold))
    story.append(RLImage(grafico_path, width=260, height=260))

    story.append(PageBreak())
    story.append(Paragraph("<b>Mapa de Acamado</b>", styles["Title"]))
    story.append(RLImage(imagen_path, width=380, height=500))
    story.append(Spacer(1, 10))
    story.append(leyenda_acamado())

    doc.build(story)
    return salida_pdf





def leyenda_acamado():
    colores_legend = [
        (colors.HexColor("#00B050"), "Sin Acamado"),  # Fine
        (colors.HexColor("#FF4C4C"), "Acamado"),      # Lodging
    ]
    
    tabla_data = []
    estilo = getSampleStyleSheet()["Normal"]
    for color_box, texto in colores_legend:
        tabla_data.append(["", Paragraph(f"<b>{texto}</b>", estilo)])
    
    t = Table(tabla_data, colWidths=[50*mm, 80*mm], rowHeights=20)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), colores_legend[0][0]),
        ('BACKGROUND', (0, 1), (0, 1), colores_legend[1][0]),
        ('BOX', (0, 0), (-1, -1), 0.6, colors.black),
        ('INNERGRID', (0, 0), (-1, -1), 0.3, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    return t

# ---------- MAIN ----------
if __name__ == "__main__":
    
    os.makedirs("salidas", exist_ok=True)
    plantilla_pdf = "plantilla_3_hojas.pdf"

    for pdf_original in glob.glob("entradas/*.pdf"):
        nombre_base = os.path.splitext(os.path.basename(pdf_original))[0]

        text = extract_text_from_pdf(pdf_original)
        datos = extraer_datos_acamado(text)
        grafico_path = generar_grafico_pastel_acamado(datos["tabla_acamado"])
        imagen_path = extraer_imagen_por_indice(pdf_original)

        contenido_pdf = generar_pdf_acamado(datos, grafico_path, imagen_path)

        # Fusionar con plantilla
        reader_contenido = PdfReader(contenido_pdf)
        reader_plantilla = PdfReader(plantilla_pdf)
        writer = PdfWriter()
        for i, page in enumerate(reader_contenido.pages):
            fondo = reader_plantilla.pages[min(i, len(reader_plantilla.pages) - 1)]
            fondo.merge_page(page)
            writer.add_page(fondo)

        salida_final = f"salidas/{nombre_base}_acamado.pdf"
        with open(salida_final, "wb") as f:
            writer.write(f)

        # Limpiar
        for tmp in [grafico_path, imagen_path, contenido_pdf]:
            if os.path.exists(tmp):
                os.remove(tmp)

