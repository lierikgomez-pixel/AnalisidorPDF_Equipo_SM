# Analizador de PDFs con Flask

Sube un PDF y obtén: **resumen del artículo** (nombre, autores, fecha, objetivo,
metodología, muestra/población y resultados), ficha bibliográfica y cita APA 7,
metadatos, nº de páginas, palabras, palabras clave, tablas, detalle por página
y descarga del texto extraído. La búsqueda de términos sigue disponible en la API.

El resumen se genera de forma automática, sin APIs ni claves: detecta encabezados
(`Objetivo`, `Metodología`, `Muestra`, `Resultados`, etc.) y, si no los hay, busca
frases clave en el resumen/abstract y en el resto del texto. Cada campo indica su
origen y se puede editar, copiar o descargar como `.txt`.

## Instalación

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Abre http://127.0.0.1:5000

## API JSON

```bash
curl -F pdf=@documento.pdf -F term=metodología http://127.0.0.1:5000/api/analyze
```

## Ficha bibliográfica y cita APA 7
Al analizar un PDF, la app detecta título, autor(es), año, fecha, lugar y editorial/institución, y arma la cita APA 7.
- Si el PDF contiene un **DOI** y hay internet, los datos se consultan en Crossref (más fiables).
- Si no, se leen de la portada (texto de mayor tamaño, líneas de autores, fechas, "Ciudad, Estado. Mes de año") y, como último recurso, de los metadatos del archivo.
- Cada campo indica de dónde salió y se puede **editar**: la cita se recalcula al instante y se copia con cursivas.
- Tipos soportados: libro/informe/documento, artículo de revista y tesis.

## Biblioteca de documentos

Cada PDF analizado se guarda en el servidor y queda disponible en
**`/biblioteca`**, un gestor de archivos donde puedes:

- buscar por título, autor, nombre de archivo o texto del documento;
- ordenar por fecha, título o tamaño;
- abrir el análisis completo de nuevo desde el título (aunque reinicies el servidor);
- abrir el **PDF original** en otra pestaña del navegador o descargarlo;
- descargar el resumen `.txt`;
- eliminar documentos.

En disco, la biblioteca vive en `data/`:

```
data/
├── index.json        # índice para listar y buscar
├── documents/        # PDFs originales (<id>.pdf)
└── results/          # análisis completos (<id>.json)
```

Puedes cambiar la ubicación con la variable de entorno `PDF_ANALYZER_DATA`.
Para versionar los documentos fuera del repositorio, deja `data/` fuera de Git
(ya está en `.gitignore`).

### API del gestor

```bash
GET    /api/documents                  # ?q=texto&orden=recent|oldest|name|size
GET    /api/documents/<id>             # análisis completo
GET    /api/documents/<id>/file        # PDF original
PATCH  /api/documents/<id>             # {"nombre": "nuevo.pdf"}
DELETE /api/documents/<id>
```

## Estructura

```
pdf_analyzer/
├── app.py            # rutas Flask, API y logos institucionales
├── analyzer.py       # lógica de análisis (pypdf + pdfplumber)
├── citation.py       # datos bibliográficos y formato APA 7
├── resumen.py        # resumen estructurado del artículo (sin APIs)
├── storage.py        # biblioteca persistente (PDFs + JSON en data/)
├── templates/        # base, index, result, biblioteca
├── static/           # estilos y logos (UNCA, Informática, LIDES)
└── data/             # documentos y análisis guardados (no se versiona)
```

## Logos institucionales

La portada muestra los logos de la **UNCA**, la **Licenciatura en Informática**
y el **LIDES**. Se leen desde `static/`; elige el primero disponible de cada
grupo en `LOGO_GROUPS` (`app.py`). Para cambiar el del LIDES, reemplaza
`static/logo_lides.jpeg` (o agrega `static/logo_lides.png`, que tiene prioridad).

## Notas
- PDFs escaneados (solo imagen) no tienen texto: necesitarían OCR (pytesseract + pdf2image).
- Los resultados y los PDFs se guardan en `data/`; define `SECRET_KEY` en producción.
- La búsqueda de la biblioteca revisa metadatos y los primeros 8 000 caracteres de cada documento.

## Diseño
La interfaz usa un estilo "glass" (vidrio esmerilado sobre fondo desenfocado).
Para usar una foto real de fondo, guarda `static/bg.jpg` y descomenta la línea `--photo` al inicio de `static/style.css`.
