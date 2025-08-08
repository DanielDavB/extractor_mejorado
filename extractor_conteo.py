import os
import re
import glob
import fitz  # PyMuPDF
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
import matplotlib.pyplot as plt

# === FUNCIONES ===

def extract_text_from_pdf(pdf_path):
    reader = PdfReader(pdf_path)
    full_text = ""
    for page in reader.pages:
        full_text += page.extract_text()
    return full_text

def extract_data(text):
    data = {}

    def search(pattern, default="NO ENCONTRADO", group=1, flags=0):
        match = re.search(pattern, text, flags)
        try:
            return match.group(group).strip() if match else default
        except IndexError:
            return match.group(0).strip() if match else default

    name_match = re.search(r"(Conteo\s*-\s*.*?)-\s*Analysis\s*name:", text)
    data['Nombre del análisis'] = name_match.group(1).strip() if name_match else "NO ENCONTRADO"
    data['Ubicación'] = search(r"(Alto de Barajas)")
    data['Fecha del análisis'] = search(r"(\d{2}/\d{2}/\d{4})")
    data['Responsable'] = search(r"(Isaac Alejandro)")

    cultivo_match = re.search(r"Crop:\s*([a-zA-Z]+)", text)
    data['Cultivo'] = cultivo_match.group(1) if cultivo_match else "NO ENCONTRADO"

    fase_match = re.search(r"\)\s*\d+%\s*([a-zA-Z0-9]{2})", text)
    data['Fase de crecimiento'] = fase_match.group(1) if fase_match else "NO ENCONTRADO"

    area_match = re.search(r"([0-9]+\.[0-9]+)\s*Hectare\s*Field\s*area", text)
    data['Área del campo'] = area_match.group(1) + " hectáreas" if area_match else "NO ENCONTRADO hectáreas"

    conteo_match = re.search(r"([0-9,]+)\s+[0-9,.]+\s*/\s*Hectare", text)
    data['Conteo total de plantas'] = conteo_match.group(1).replace(",", "") if conteo_match else "NO ENCONTRADO"

    densidades = re.findall(r"([0-9,.]+)\s*/\s*Hectare", text)
    if len(densidades) >= 2:
        data['Densidad promedio obtenida'] = densidades[1] + " plantas/hectárea"
        data['Densidad de siembra planeada'] = densidades[0] + " plantas/hectárea"
    else:
        data['Densidad promedio obtenida'] = "NO ENCONTRADO"
        data['Densidad de siembra planeada'] = "NO ENCONTRADO"

    data['Total de plantas esperadas'] = search(r"PLANNED SEEDING DENSITY\s*([0-9,]+)").replace(",", "")
    data['Déficit (bajo norma)'] = search(r"Additional information:.*?(\d+)%", flags=re.DOTALL) + "%"

    return data

def linea_horizontal_ancha(ancho=400, alto=1, color=colors.HexColor("#00476C")):
    d = Drawing(ancho, alto + 2)
    d.add(Line(0, alto / 2, ancho, alto / 2, strokeColor=color, strokeWidth=2))
    return d

def leyenda_colores_conteo():
    colores = [
        (colors.HexColor("#3CB371"), "Excellent"),
        (colors.HexColor("#FFD700"), "Good"),
        (colors.HexColor("#FF6347"), "Poor")
    ]
    tabla_data = []
    for color, texto in colores:
        tabla_data.append([
            "",
            Paragraph(f"<b>{texto}</b>", getSampleStyleSheet()["Normal"])
        ])
    t = Table(tabla_data, colWidths=[50*mm, 80*mm], rowHeights=20)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), colores[0][0]),
        ('BACKGROUND', (0, 1), (0, 1), colores[1][0]),
        ('BACKGROUND', (0, 2), (0, 2), colores[2][0]),
        ('BOX', (0, 0), (-1, -1), 0.6, colors.green),
        ('INNERGRID', (0, 0), (-1, -1), 0.3, colors.green),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    return t

def extraer_ultima_imagen(pdf_path, output_path="ultima_imagen.png"):
    doc = fitz.open(pdf_path)
    last_page = doc[-1]
    images = last_page.get_images(full=True)
    if not images:
        raise ValueError("No se encontraron imágenes en la última página.")
    xref = images[-5][0]
    pix = fitz.Pixmap(doc, xref)
    if pix.n > 4:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    pix.save(output_path)
    return output_path

def generar_grafico_conteo(total_esperadas, total_contadas, output="grafico_conteo.png"):
    etiquetas = ['Recommended plants', 'Counted plants']
    valores = [int(total_esperadas), int(total_contadas)]
    colores = ['#003f5c', '#7bc043']

    fig, ax = plt.subplots(figsize=(6, 4))
    barras = ax.bar(etiquetas, valores, color=colores)

    for bar, valor in zip(barras, valores):
        yval = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, yval + 50000, f"{valor:,}", ha='center', va='bottom', fontsize=10)

    ax.set_ylim(0, max(valores) * 1.2)
    ax.set_ylabel("Número de plantas")
    ax.set_title("Comparativa de Plantas Recomendadas vs Contadas")
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.legend(etiquetas, loc='upper center')

    plt.tight_layout()
    plt.savefig(output, dpi=150)
    plt.close()
    return output

def generar_pdf_conteo(datos, imagen_final, grafico_conteo_path, salida_pdf="temp_contenido.pdf"):
    doc = SimpleDocTemplate(salida_pdf, pagesize=A4, rightMargin=50, leftMargin=50, topMargin=60, bottomMargin=50)
    story = []
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    bold = styles["Heading2"]

    story.append(Paragraph("<b>Informe de Conteo de Plantas</b>", styles["Title"]))
    story.append(Spacer(1, 6))
    story.append(linea_horizontal_ancha())
    story.append(Spacer(1, 16))

    for k, v in [
        ("Responsable", datos["Responsable"]),
        ("Ubicación", datos["Ubicación"]),
        ("Fecha", datos["Fecha del análisis"]),
        ("Cultivo", datos["Cultivo"]),
        ("Fase de crecimiento", datos["Fase de crecimiento"]),
        ("Área del campo", datos["Área del campo"]),
        ("Nombre del análisis", datos["Nombre del análisis"]),
    ]:
        story.append(Paragraph(f"<b>{k}:</b> {v}", normal))
        story.append(Spacer(1, 6))

    story.append(Spacer(1, 14))
    story.append(Paragraph("<b>Resumen de Conteo</b>", bold))
    story.append(Spacer(1, 8))

    tabla_data = [
        ["Concepto", "Valor"],
        ["Conteo total de plantas", datos["Conteo total de plantas"]],
        ["Densidad promedio obtenida", datos["Densidad promedio obtenida"]],
        ["Densidad de siembra planeada", datos["Densidad de siembra planeada"]],
        ["Total de plantas esperadas", datos["Total de plantas esperadas"]],
        ["Déficit (bajo norma)", datos["Déficit (bajo norma)"]],
    ]

    tabla = Table(tabla_data, colWidths=[200, 240])
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#00476C")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 11),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('ALIGN', (0, 1), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(tabla)

    story.append(Paragraph("<b>Comparativa de Conteo</b>", styles["Heading2"]))
    story.append(Spacer(1, 10))
    story.append(RLImage(grafico_conteo_path, width=400, height=280))
    story.append(Spacer(1, 20))
    story.append(PageBreak())
    story.append(Paragraph("<b>Mapa de Presión</b>", styles["Title"]))
    story.append(Spacer(1, 10))
    story.append(RLImage(imagen_final, width=380, height=500))
    story.append(Spacer(1, 12))
    story.append(leyenda_colores_conteo())

    doc.build(story)
    return salida_pdf

def combinar_con_plantilla(contenido_pdf, plantilla_pdf, nombre_salida):
    carpeta_salida = os.path.dirname(nombre_salida)
    nombre_pdf = os.path.basename(nombre_salida)
    nuevo_nombre = "artifields_" + nombre_pdf
    salida_final = os.path.join(carpeta_salida, nuevo_nombre)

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

# === MAIN ===
if __name__ == "__main__":
    os.makedirs("entradas", exist_ok=True)
    os.makedirs("salidas", exist_ok=True)

    plantilla_pdf = "plantilla_3_hojas.pdf"
    pdfs = glob.glob("entradas/*.pdf")
    if not pdfs:
        print("❌ No se encontró ningún PDF en 'entradas'.")
        exit()

    pdf_original = pdfs[0]
    nombre_base = os.path.splitext(os.path.basename(pdf_original))[0]
    salida_final = f"salidas/{nombre_base}_reporte.pdf"

    text = extract_text_from_pdf(pdf_original)
    datos = extract_data(text)
    imagen_final = extraer_ultima_imagen(pdf_original)

    grafico_conteo_path = generar_grafico_conteo(
        datos["Total de plantas esperadas"],
        datos["Conteo total de plantas"]
    )

    contenido_pdf = generar_pdf_conteo(datos, imagen_final, grafico_conteo_path)
    combinar_con_plantilla(contenido_pdf, plantilla_pdf, salida_final)

    for archivo in [contenido_pdf, imagen_final, grafico_conteo_path]:
        if os.path.exists(archivo):
            try:
                os.remove(archivo)
                print(f"🗑️ Eliminado temporal: {archivo}")
            except Exception as e:
                print(f"⚠️ No se pudo eliminar {archivo}: {e}")