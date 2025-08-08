# generar_reporte_vigor.py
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
from reportlab.graphics.shapes import Drawing, Line

# ========== UTILIDADES BASE ==========

def extract_text_from_pdf(pdf_path):
    """Extrae texto con PyPDF2 (rápido) como cadena única."""
    reader = PdfReader(pdf_path)
    parts = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        parts.append(txt)
    return "\n".join(parts)

def safe_search(text, pattern, group=1, default="NO ENCONTRADO", flags=0):
    m = re.search(pattern, text, flags)
    if not m:
        return default
    try:
        return m.group(group).strip()
    except IndexError:
        return (m.group(0) or default).strip()

# ========== EXTRACCIÓN VIGOR ==========
def extraer_datos_vigor(text):
    """
    Devuelve un dict con:
      ubicacion, responsable, fecha, cultivo, area_total_ha, etapa, analisis,
      vigor_promedio_pct, tabla_vigor -> lista de tuplas (nivel, ha, pct)
    """

    datos = {}

    # Ubicación, Responsable, Fecha
    datos["ubicacion"]   = safe_search(text, r"(Alto de Barajas)")
    datos["responsable"] = safe_search(text, r"(Isaac Alejandro)")
    datos["fecha"]       = safe_search(text, r"(\d{2}-\d{2}-\d{4})")

    # --- Cultivo ---
    # Ejemplo problemático: "Crop: Field area: oatPLANT HEALTH MONITORING"
    # Paramos antes de: 2+ mayúsculas seguidas (PLANT...), salto de línea, espacio o fin.
    cultivo = safe_search(
        text,
        r"Crop:\s*(?:Field\s*area:\s*)?([A-Za-z]+?)(?=[\r\n\s]|$|[A-Z]{2,})"
    )
    # Saneo adicional por si el extractor pegó "PLANT..." dentro del grupo
    if cultivo != "NO ENCONTRADO":
        cultivo = re.sub(r"(PLANT.*)$", "", cultivo, flags=re.IGNORECASE).strip()
    datos["cultivo"] = cultivo

    # Área total: “2.91 Hectare” o “5.20 Hectare”
    datos["area_total_ha"] = safe_search(text, r"([0-9]+\.[0-9]+)\s*Hectare")

    # --- Etapa (Growing stage) ---
    # Formato observado: "L4\nGrowing stage:" (valor ANTES de la etiqueta)
    etapa = safe_search(text, r"([Ll]\d)\s*[\r\n\s]*Growing\s*stage\s*:", default="NO ENCONTRADO")
    if etapa == "NO ENCONTRADO":
        etapa = safe_search(text, r"Growing\s*stage\s*:\s*([A-Za-z0-9]+)", default="NO ENCONTRADO")
    if etapa != "NO ENCONTRADO":
        etapa = etapa.upper()
    datos["etapa"] = etapa

    # --- Nombre del análisis ---
    # Ej.: "Vigor - ADB- Pivote 1 Este -\n L4 \nGrowing stage:"
    analisis = safe_search(
        text,
        r"(Vigor\s*-\s*.*?)(?:-\s*)?[\r\n\s]*[Ll]\d[\r\n\s]*Growing\s*stage\s*:",
        flags=re.DOTALL
    )
    if analisis == "NO ENCONTRADO":
        analisis = safe_search(
            text,
            r"(Vigor\s*-\s*.*?)-\s*Analysis\s*name\s*:",
            flags=re.DOTALL
        )
    datos["analisis"] = analisis

    # --- Tabla de Vigor ---
    # --- Tabla de Vigor ---
    patron_filas = r"(Excellent Vigor|Good Vigor|Poor Vigor|No Vegetation)\s+([0-9.]+)\s+([0-9.]+)%"
    filas = re.findall(patron_filas, text, flags=re.IGNORECASE)

    # Mapeo a español
    traduccion = {
        "excellent vigor": "Vigor Excelente",
        "good vigor": "Buen Vigor",
        "poor vigor": "Vigor Pobre",
        "no vegetation": "Sin Vegetación"
    }

    tabla_vigor = []
    for nivel, ha, pct in filas:
        nivel_esp = traduccion.get(nivel.lower(), nivel)
        tabla_vigor.append((nivel_esp, float(ha), float(pct)))

    # Asegura los 4 niveles en orden
    niveles_canon = ["Vigor Excelente", "Buen Vigor", "Vigor Pobre", "Sin Vegetación"]
    presentes = {n for (n, _, _) in tabla_vigor}
    for n in niveles_canon:
        if n not in presentes:
            tabla_vigor.append((n, 0.0, 0.0))
    tabla_vigor.sort(key=lambda x: niveles_canon.index(x[0]))
    datos["tabla_vigor"] = tabla_vigor


    # --- Vigor promedio ---
    vigor_prom = safe_search(text, r"AVERAGE\s+PLANT\s+VIGOR\s+IS:\s*([\d.]+)%")
    if vigor_prom == "NO ENCONTRADO":
        m = re.search(r"AVERAGE\s+PLANT\s+VIGOR\s+IS:\s*(?:[\r\n]+\s*){0,3}([\d.]+)%", text, flags=re.IGNORECASE)
        if m:
            vigor_prom = m.group(1)
    datos["vigor_promedio_pct"] = vigor_prom

    print("Datos extraídos:", datos)
    return datos



# ========== TABLA Y GRÁFICOS ==========

def tabla_vigor_coloreada(datos):
    """
    Crea una tabla tipo infografía:
    Nivel | % | Hectáreas
    """
    styles = getSampleStyleSheet()
    estilo = styles["Normal"]
    estilo.fontName = "Helvetica-Bold"
    estilo.fontSize = 10

    # Colores por nivel
    colores_map = {
        "Vigor Excelente": "#47A7DB",
        "Excellent Vigor": "#47A7DB",
        "Buen Vigor": "#3CB371",
        "Good Vigor": "#3CB371",
        "Vigor Pobre": "#FFD700",
        "Poor Vigor": "#FFD700",
        "Sin Vegetación": "#FF6347",
        "No Vegetation": "#FF6347"
    }

    tabla = [["Nivel", "%", "Hectáreas"]]
    for nivel, ha, pct in datos["tabla_vigor"]:
        color_hex = colores_map.get(nivel, "#888888")
        html = f'<font color="{color_hex}">●</font> {nivel}'
        tabla.append([Paragraph(html, estilo), f"{pct:.2f}%", f"{ha:.2f}"])

    t = Table(tabla, colWidths=[80*mm, 30*mm, 30*mm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#00476C")),
        ('TEXTCOLOR',   (0, 0), (-1, 0), colors.white),
        ('FONTNAME',    (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE',    (0, 0), (-1, 0), 11),
        ('ALIGN',       (0, 0), (-1, 0), 'CENTER'),
        ('BOTTOMPADDING', (0,0), (-1,0), 10),
        ('TOPPADDING',    (0,0), (-1,0), 10),

        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('ALIGN',    (1, 1), (-1, -1), 'CENTER'),
        ('LEFTPADDING', (0, 1), (-1, -1), 6),
        ('BOTTOMPADDING',(0, 1), (-1, -1), 8),
        ('TOPPADDING',   (0, 1), (-1, -1), 8),

        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    return t

def generar_grafico_pastel_vigor(tabla_vigor, salida="grafico_vigor.png"):
    """
    Pie chart con % por nivel.
    tabla_vigor: lista de (nivel, ha, pct)
    """
    etiquetas = [n for (n, _, _) in tabla_vigor]
    valores = [pct for (_, _, pct) in tabla_vigor]
    # Colores consistentes con la tabla
    colores = ['#47A7DB', '#3CB371', '#FFD700', '#FF6347']


    plt.figure(figsize=(5, 5))
    plt.pie(valores, labels=etiquetas, colors=colores, autopct='%1.1f%%', startangle=90)
    plt.axis('equal')
    plt.tight_layout()
    plt.savefig(salida, dpi=150)
    plt.close()
    return salida

# ========== IMÁGENES DEL PDF ==========

def extraer_imagen_por_indice(pdf_path, page_index=-1, image_index=-2, output_path="imagen_vigor.png"):
    """
    Extrae una imagen de una página por índice.
      page_index: -1 (última), 0..N
      image_index: -1 (última), -2 (penúltima), 0..M
    """
    doc = fitz.open(pdf_path)
    page = doc[page_index]
    images = page.get_images(full=True)
    if not images:
        raise ValueError("No se encontraron imágenes en la página seleccionada.")
    # soporta negativos
    if abs(image_index) > len(images):
        raise ValueError(f"No hay suficientes imágenes: len={len(images)}, pediste idx={image_index}")
    xref = images[image_index][0]
    pix = fitz.Pixmap(doc, xref)
    if pix.n > 4:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    pix.save(output_path)
    return output_path

# ========== PDF (ReportLab) ==========

def linea_horizontal_ancha(ancho=400, alto=1, color=colors.HexColor("#00476C")):
    d = Drawing(ancho, alto + 2)
    d.add(Line(0, alto / 2, ancho, alto / 2, strokeColor=color, strokeWidth=2))
    return d

def leyenda_vigor():
    colores_legend = [
        (colors.HexColor("#47A7DB"), "Vigor Excelente"),
        (colors.HexColor("#3CB371"), "Buen Vigor"),
        (colors.HexColor("#FFD700"), "Vigor Pobre"),
        (colors.HexColor("#FF6347"), "Sin Vegetación"),
    ]
    tabla_data = []
    for color_box, texto in colores_legend:
        tabla_data.append(["", Paragraph(f"<b>{texto}</b>", getSampleStyleSheet()["Normal"])])

    t = Table(tabla_data, colWidths=[50*mm, 80*mm], rowHeights=20)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), colores_legend[0][0]),
        ('BACKGROUND', (0, 1), (0, 1), colores_legend[1][0]),
        ('BACKGROUND', (0, 2), (0, 2), colores_legend[2][0]),
        ('BACKGROUND', (0, 3), (0, 3), colores_legend[3][0]),
        ('BOX', (0, 0), (-1, -1), 0.6, colors.green),
        ('INNERGRID', (0, 0), (-1, -1), 0.3, colors.green),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    return t



def generar_pdf_vigor(datos, grafico_path, imagen_path, salida_pdf="temp_vigor.pdf"):
    doc = SimpleDocTemplate(salida_pdf, pagesize=A4, rightMargin=50, leftMargin=50, topMargin=60, bottomMargin=50)
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    bold = styles["Heading2"]

    story = []
    story.append(Paragraph("<b>Informe de Vigor de Plantas</b>", styles["Title"]))
    story.append(Spacer(1, 6))
    story.append(linea_horizontal_ancha())
    story.append(Spacer(1, 14))

    # Datos generales
    pares = [
        ("Análisis", datos.get("analisis", "NO ENCONTRADO")),
        ("Ubicación", datos.get("ubicacion", "NO ENCONTRADO")),
        ("Responsable", datos.get("responsable", "NO ENCONTRADO")),
        ("Fecha", datos.get("fecha", "NO ENCONTRADO")),
        ("Cultivo", datos.get("cultivo", "NO ENCONTRADO")),
        ("Etapa", datos.get("etapa", "NO ENCONTRADO")),
        ("Área total", f"{datos.get('area_total_ha', 'NO ENCONTRADO')} ha"),
        ("Vigor promedio", f"{datos.get('vigor_promedio_pct', '0')}%"),
    ]
    for k, v in pares:
        story.append(Paragraph(f"<b>{k}:</b> {v}", normal))
        story.append(Spacer(1, 6))

    story.append(Spacer(1, 12))
    story.append(Paragraph("<b>Tabla de Vigor</b>", bold))
    story.append(Spacer(1, 8))
    story.append(tabla_vigor_coloreada(datos))
    story.append(Spacer(1, 14))

    story.append(Paragraph("<b>Distribución de Vigor</b>", bold))
    story.append(Spacer(1, 8))
    story.append(RLImage(grafico_path, width=260, height=260))

    # Página 2: imagen + leyenda
    story.append(PageBreak())
    story.append(Paragraph("<b>Mapa de Vigor</b>", styles["Title"]))
    story.append(Spacer(1, 10))
    story.append(RLImage(imagen_path, width=380, height=500))
    story.append(Spacer(1, 12))
    story.append(leyenda_vigor())

    doc.build(story)
    return salida_pdf

# ========== FUSIÓN CON PLANTILLA ==========

def combinar_con_plantilla(contenido_pdf, plantilla_pdf, nombre_salida):
    carpeta_salida = os.path.dirname(nombre_salida)
    nombre_pdf = os.path.basename(nombre_salida)
    salida_final = os.path.join(carpeta_salida, "artifields_" + nombre_pdf)

    reader_contenido = PdfReader(contenido_pdf)
    reader_plantilla = PdfReader(plantilla_pdf)
    writer = PdfWriter()

    for i, page in enumerate(reader_contenido.pages):
        fondo = reader_plantilla.pages[min(i, len(reader_plantilla.pages) - 1)]
        fondo.merge_page(page)
        writer.add_page(fondo)

    with open(salida_final, "wb") as f:
        writer.write(f)
    print(f"✅ PDF generado: {salida_final}")

# ========== MAIN ==========

if __name__ == "__main__":
    os.makedirs("entradas", exist_ok=True)
    os.makedirs("salidas", exist_ok=True)

    plantilla_pdf = "plantilla_3_hojas.pdf"
    pdfs = glob.glob("entradas/*.pdf")
    if not pdfs:
        print("❌ No se encontró ningún PDF en 'entradas'.")
        raise SystemExit(1)

    pdf_original = pdfs[0]
    nombre_base = os.path.splitext(os.path.basename(pdf_original))[0]
    salida_final = f"salidas/{nombre_base}_vigor.pdf"

    # 1) Extraer texto y datos
    text = extract_text_from_pdf(pdf_original)
    datos = extraer_datos_vigor(text)

    # 2) Generar gráfico de pastel
    grafico_path = generar_grafico_pastel_vigor(datos["tabla_vigor"])

    # 3) Extraer imagen del PDF (por defecto: penúltima imagen de la última página)
    #    Ajusta image_index si necesitas otra (p.ej. -1 última, -3 antepenúltima)
    imagen_path = extraer_imagen_por_indice(pdf_original, page_index=-1, image_index=-1, output_path="imagen_vigor.png")

    # 4) Generar PDF de contenido
    contenido_pdf = generar_pdf_vigor(datos, grafico_path, imagen_path)

    # 5) Fusionar con plantilla
    combinar_con_plantilla(contenido_pdf, plantilla_pdf, salida_final)

    # 6) Limpiar temporales
    for tmp in [grafico_path, imagen_path, contenido_pdf]:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
                print(f"🗑️ Eliminado temporal: {tmp}")
        except Exception as e:
            print(f"⚠️ No se pudo eliminar {tmp}: {e}")
