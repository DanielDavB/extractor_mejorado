import fitz
import re
import os
import matplotlib.pyplot as plt
from PIL import Image
from PyPDF2 import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Spacer, Image as RLImage,
    Table, TableStyle, Paragraph, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.graphics.shapes import Drawing, Line

# === 1. Extraer datos ===
def extraer_datos(pdf_path):
    doc = fitz.open(pdf_path)
    texto = "\n".join(p.get_text() for p in doc)

    def safe(pattern, default="Desconocido", group=1):
        m = re.search(pattern, texto)
        return m.group(group) if m else default

    tabla = re.findall(r"(Fine|Low Weed Pressure|High Weed Pressure)\s+([0-9.]+)%\s+([0-9.]+)", texto, re.IGNORECASE)
    traducciones = {
        "Fine": "Sin problemas",
        "Low Weed Pressure": "Baja presión",
        "High Weed Pressure": "Alta presión"
    }
    tabla_traducida = [(traducciones.get(n, n), p, h) for n, p, h in tabla]

    return {
        "responsable": safe(r"Survey date:\s*(.*?)\n"),
        "fecha": safe(r"(\d{2}-\d{2}-\d{4})"),
        "ubicacion": safe(r"\n(Etzatlan.*?)\n"),
        "cultivo": safe(r"Field area:\s*(\w+)").capitalize(),
        "area_total": safe(r"(\d+\.\d+)\s*Hectare"),
        "area_estres": safe(r"(\d+\.\d+)\s*ha\s*="),
        "porcentaje_estres": safe(r"(\d+)%\s*field"),
        "etapa": safe(r"(V\d)", default="V?"),
        "analisis": safe(r"(MALEZAS_\w+)", default="Sin nombre"),
        "tabla": tabla_traducida
    }

# === 2. Tabla coloreada
def tabla_coloreada(datos):
    styles = getSampleStyleSheet()
    estilo = styles["Normal"]
    estilo.fontName = "Helvetica-Bold"
    estilo.fontSize = 10

    colores = {
        "Fine": "#3CB371",
        "Sin problemas": "#3CB371",
        "Baja presión": "#FFD700",
        "Alta presión": "#FF6347"
    }

    tabla_data = [["Nivel", "%", "Hectáreas"]]
    for nivel, porc, ha in datos["tabla"]:
        color_hex = colores.get(nivel, "#888888")
        html = f'<font color="{color_hex}">●</font> {nivel}'
        celda = Paragraph(html, estilo)
        tabla_data.append([celda, f"{porc}%", ha])

    t = Table(tabla_data, colWidths=[65*mm, 30*mm, 30*mm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#00476C")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 11),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
        ('TOPPADDING', (0, 0), (-1, 0), 10),
        ('FONTNAME', (1, 1), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
        ('ALIGN', (1, 1), (-1, -1), 'CENTER'),
        ('LEFTPADDING', (0, 1), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 8),
        ('TOPPADDING', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    return t

# === 3. Gráfico de pastel
def generar_grafico(tabla, salida="grafico_pastel.png"):
    etiquetas = [fila[0] for fila in tabla]
    valores = [float(fila[1]) for fila in tabla]
    colores = ['#3CB371', '#FFD700', '#FF6347']

    plt.figure(figsize=(5, 5))
    plt.pie(valores, labels=etiquetas, colors=colores, autopct='%1.1f%%', startangle=90)
    plt.axis('equal')
    plt.tight_layout()
    plt.savefig(salida, dpi=150)
    plt.close()
    return salida

# === 4. Extraer imagen del PDF original
def extraer_ultima_imagen(pdf_path, output_path="ultima_imagen.png"):
    doc = fitz.open(pdf_path)
    last_page = doc[-1]
    images = last_page.get_images(full=True)
    if not images:
        raise ValueError("No se encontraron imágenes en la última página.")
    xref = images[-1][0]
    pix = fitz.Pixmap(doc, xref)
    if pix.n > 4:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    pix.save(output_path)
    return output_path

# === 5. Leyenda en tabla decorativa tipo infografía
def leyenda_estres_tabla():
    colores = [
        (colors.HexColor("#3CB371"), "Sin problemas"),
        (colors.HexColor("#FFD700"), "Baja presión"),
        (colors.HexColor("#FF6347"), "Alta presión")
    ]
    tabla_data = []
    for color, texto in colores:
        tabla_data.append([
            "",  # color block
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

# === 6. Línea decorativa horizontal
def linea_horizontal_ancha(ancho=400, alto=1, color=colors.HexColor("#00476C")):
    d = Drawing(ancho, alto + 2)
    d.add(Line(0, alto / 2, ancho, alto / 2, strokeColor=color, strokeWidth=2))
    return d

# === 7. Crear contenido sobre fondo
def generar_pdf_contenido(datos, grafico_path, imagen_final, salida_pdf="temp_contenido.pdf"):
    doc = SimpleDocTemplate(salida_pdf, pagesize=A4, rightMargin=50, leftMargin=50, topMargin=60, bottomMargin=50)
    story = []
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    bold = styles["Heading2"]

    story.append(Paragraph("<b>Informe de Detección de Malezas</b>", styles["Title"]))
    story.append(Spacer(1, 6))
    story.append(linea_horizontal_ancha())
    story.append(Spacer(1, 16))

    for k, v in [
        ("Responsable", datos["responsable"]),
        ("Ubicación", datos["ubicacion"]),
        ("Fecha", datos["fecha"]),
        ("Cultivo", datos["cultivo"]),
        ("Etapa", datos["etapa"]),
        ("Área total", f"{datos['area_total']} ha"),
        ("Análisis", datos["analisis"]),
    ]:
        story.append(Paragraph(f"<b>{k}:</b> {v}", normal))
        story.append(Spacer(1, 6))

    story.append(Spacer(1, 14))
    story.append(Paragraph("<b>Tabla de Estrés</b>", bold))
    story.append(Spacer(1, 8))
    story.append(tabla_coloreada(datos))
    story.append(Spacer(1, 20))
    story.append(RLImage(grafico_path, width=250, height=250))
    story.append(Spacer(1, 20))
    story.append(Paragraph(f"<b>Área con estrés total:</b> {datos['area_estres']} ha = {datos['porcentaje_estres']}%", normal))

    story.append(PageBreak())
    story.append(titulo_principal("Mapa de presión"))
    # story.append(Paragraph("<b><font color='#00476C' size=14>Mapa de presión</font></b>", bold))
    story.append(Spacer(1, 10))
    story.append(RLImage(imagen_final, width=380, height=500))
    story.append(Spacer(1, 12))
    story.append(leyenda_estres_tabla())
    doc.build(story)
    return salida_pdf

def titulo_principal(texto):
    return Paragraph(f'<para align="center"><font name="Helvetica-Bold" size=16>{texto}</font></para>', getSampleStyleSheet()["Normal"])

# === 8. Fusionar fondo plantilla
def combinar_con_plantilla(contenido_pdf, plantilla_pdf, nombre_salida):
    # Extraer nombre del archivo sin la ruta
    carpeta_salida = os.path.dirname(nombre_salida)
    nombre_pdf = os.path.basename(nombre_salida)
    nuevo_nombre = "artifields_" + nombre_pdf
    salida_final = os.path.join(carpeta_salida, nuevo_nombre)

    # Fusionar PDF
    reader_contenido = PdfReader(contenido_pdf)
    reader_plantilla = PdfReader(plantilla_pdf)
    writer = PdfWriter()

    for i, page in enumerate(reader_contenido.pages):
        fondo = reader_plantilla.pages[min(i, len(reader_plantilla.pages) - 1)]
        fondo.merge_page(page)
        writer.add_page(fondo)

    # Guardar salida
    with open(salida_final, "wb") as f:
        writer.write(f)
    print(f"✅ PDF generado: {salida_final}")


# === 9. MAIN ===
if __name__ == "__main__":
    import glob

    # Asegurarse de que existan las carpetas necesarias
    os.makedirs("entradas", exist_ok=True)
    os.makedirs("salidas", exist_ok=True)

    plantilla_pdf = "plantilla_3_hojas.pdf"

    # Buscar el primer archivo PDF en la carpeta entradas
    pdfs_en_entrada = glob.glob("entradas/*.pdf")
    if not pdfs_en_entrada:
        print("❌ No se encontró ningún PDF en la carpeta 'entradas'.")
        exit()

    pdf_original = pdfs_en_entrada[0]
    nombre_base = os.path.splitext(os.path.basename(pdf_original))[0]
    salida_final = f"salidas/{nombre_base}_reporte.pdf"

    # Procesamiento
    datos = extraer_datos(pdf_original)
    grafico_path = generar_grafico(datos["tabla"])
    imagen_final = extraer_ultima_imagen(pdf_original)
    contenido_pdf = generar_pdf_contenido(datos, grafico_path, imagen_final)
    combinar_con_plantilla(contenido_pdf, plantilla_pdf, salida_final)

    # Limpiar archivos temporales
    for archivo in [grafico_path, imagen_final, contenido_pdf]:
        if os.path.exists(archivo):
            try:
                os.remove(archivo)
                print(f"🗑️ Archivo temporal eliminado: {archivo}")
            except Exception as e:
                print(f"⚠️ No se pudo eliminar {archivo}: {e}")

    