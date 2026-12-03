"""Lógica de análisis de PDFs (independiente de Flask)."""
import re
from collections import Counter
from types import SimpleNamespace

import pdfplumber
from pdfminer.pdfpage import PDFPage
from pdfplumber.page import Page
from pypdf import PdfReader

from citation import extract_citation
from resumen import build_resumen

# Palabras vacías comunes en español e inglés
STOPWORDS = set("""
a al algo algunas algunos ante antes como con contra cual cuando de del desde donde durante e el ella ellas ellos en
entre era erais eran eras eres es esa esas ese eso esos esta estaba estado estas este esto estos fue fueron ha han hasta
hay la las le les lo los mas más me mi mis mucho muy nada ni no nos nosotros o os otra otros para pero poco por porque
que quien se sea sean ser si sí sin sobre su sus también tan te tiene tienen todo todos tu tus un una uno unos y ya yo
the of and to in is it that for on with as was are be by this at from or an have not but they which you all
""".split())

WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,}")

# Hasta este número de páginas se usa pdfplumber, que da mejor texto y tablas.
# Para documentos más largos se extrae el texto con pypdf (mucho más rápido y
# ligero) y la ficha bibliográfica se calcula solo con la primera página.
PLUMBER_MAX_PAGES = 200


def _clean_meta(meta):
    if not meta:
        return {}
    out = {}
    for key, value in dict(meta).items():
        out[str(key).lstrip("/")] = str(value)
    return out


def _count_images(page):
    """Cuenta imágenes de una página sin decodificarlas."""
    try:
        resources = page.get("/Resources") or {}
        xobjects = resources.get("/XObject") or {}
        return len(xobjects)
    except Exception:
        return 0


def _plumber_pages(pdf):
    """Itera páginas de pdfplumber sin guardar todas en memoria.

    ``pdf.pages`` construye y retiene una página por cada hoja del PDF; con
    libros largos eso puede ocupar varios GB. Aquí se crea una página, se usa
    y se descarta antes de pasar a la siguiente.
    """
    doctop = 0
    for number, page_obj in enumerate(PDFPage.create_pages(pdf.doc), start=1):
        page = Page(pdf, page_obj, page_number=number, initial_doctop=doctop)
        doctop += page.height
        yield number, page


def _citation(pdf, reader, all_text, filename):
    """Calcula la ficha bibliográfica; nunca debe romper el análisis."""
    try:
        return extract_citation(pdf, reader.metadata, all_text, filename)
    except Exception as e:
        return {
            "fields": {
                "tipo": "documento", "idioma": "es", "titulo": "", "autores": [],
                "anio": "", "fecha": "", "lugar": "", "editorial": "", "revista": "",
                "volumen": "", "numero": "", "paginas": "", "doi": "", "grado": "",
            },
            "sources": {},
            "apa": {"text": "", "html": ""},
            "crossref": False,
            "error": str(e),
        }


def analyze_pdf(path, search_term=None, top_n=15, filename=None):
    """Analiza un PDF y devuelve un diccionario con los resultados."""
    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            raise ValueError("El PDF está protegido con contraseña.")

    total_pages = len(reader.pages)
    result = {
        "pages": total_pages,
        "metadata": _clean_meta(reader.metadata),
        "page_details": [],
        "tables": [],
        "tables_skipped": total_pages > PLUMBER_MAX_PAGES,
    }

    all_text = []

    if total_pages <= PLUMBER_MAX_PAGES:
        first_page = None
        with pdfplumber.open(path) as pdf:
            for i, page in _plumber_pages(pdf):
                text = page.extract_text() or ""
                words = WORD_RE.findall(text)
                tables = page.extract_tables() or []
                for table in tables:
                    if table:
                        result["tables"].append({"page": i, "rows": table})
                result["page_details"].append({
                    "page": i,
                    "chars": len(text),
                    "words": len(words),
                    "images": len(page.images),
                    "tables": len(tables),
                    "preview": text[:400],
                })
                all_text.append(text)
                if first_page is None:
                    first_page = page

            # extract_citation solo necesita la primera página.
            result["citation"] = _citation(
                SimpleNamespace(pages=[first_page]), reader, all_text, filename)
    else:
        # Documentos largos: pypdf es mucho más rápido y no retiene el layout
        # completo de las 600+ páginas en memoria.
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            words = WORD_RE.findall(text)
            result["page_details"].append({
                "page": i,
                "chars": len(text),
                "words": len(words),
                "images": _count_images(page),
                "tables": 0,
                "preview": text[:400],
            })
            all_text.append(text)

        with pdfplumber.open(path, pages=[1]) as pdf:
            result["citation"] = _citation(pdf, reader, all_text, filename)

    full_text = "\n".join(all_text)
    words = [w.lower() for w in WORD_RE.findall(full_text)]
    keywords = Counter(w for w in words if w not in STOPWORDS)

    result["full_text"] = full_text
    result["total_words"] = len(words)
    result["total_chars"] = len(full_text)
    result["unique_words"] = len(set(words))
    result["reading_minutes"] = round(len(words) / 200, 1)  # ~200 ppm
    result["top_keywords"] = keywords.most_common(top_n)
    result["has_text"] = bool(full_text.strip())

    # Ficha de lectura: título, autores, fecha, objetivo, metodología, muestra y resultados
    result["resumen"] = build_resumen(
        full_text,
        page_texts=all_text,
        citation_fields=result["citation"].get("fields", {}),
    )

    if search_term:
        term = search_term.strip()
        matches = []
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        for i, text in enumerate(all_text, start=1):
            for m in pattern.finditer(text):
                start, end = max(0, m.start() - 50), min(len(text), m.end() + 50)
                matches.append({"page": i, "context": text[start:end].replace("\n", " ")})
        result["search"] = {"term": term, "count": len(matches), "matches": matches[:50]}

    return result
