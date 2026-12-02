"""Resumen estructurado de artículos científicos, sin servicios externos.

Genera los campos que se piden para una ficha de lectura: título, autores,
fecha, objetivo, metodología, muestra/población y resultados.

La estrategia es heurística y se ejecuta en tres niveles:
  1. Busca encabezados de sección ("Metodología", "Resultados", ...).
  2. Si no los hay, busca frases con palabras clave dentro del resumen/abstract.
  3. Como último recurso, busca en todo el texto.

Los resultados son orientativos: la interfaz permite corregirlos.
"""
import re
from collections import OrderedDict

# Secciones reconocidas. El orden importa: las más específicas primero.
SECTION_KEYWORDS = OrderedDict([
    ("resumen", [r"^(?:resumen|abstract)\b"]),
    ("objetivo", [r"^(?:objetivos?|objeto|prop[oó]sitos?|finalidad|aims?|purpose|goal)\b"]),
    ("metodologia", [
        r"^(?:metodolog[ií]a(?:\s+y\s+m[ée]todos?)?|m[ée]todos?|materiales\s+y\s+m[ée]todos?)\b",
        r"^(?:methodology|methods?|materials\s+and\s+methods?)\b",
    ]),
    ("muestra", [
        r"^(?:muestra|poblaci[oó]n|participantes|sujetos|casos|sample|population|participants)\b",
    ]),
    ("resultados", [r"^(?:resultados?|hallazgos?|results?|findings?)\b"]),
    ("conclusion", [r"^(?:conclusiones?|discusi[oó]n|discussion|conclusions?)\b"]),
])

# Encabezados que cierran la sección actual (no nos interesa su contenido).
CLOSING_KEYWORDS = [
    r"^(?:introducci[oó]n|introduction|marco\s+te[oó]rico|antecedentes|planteamiento)\b",
    r"^(?:problema|pregunta\s+de\s+investigaci[oó]n|hip[oó]tesis|estado\s+del\s+arte)\b",
    r"^(?:palabras\s+clave|keywords|referencias|bibliograf[ií]a|anexos?|ap[ée]ndice)\b",
    r"^(?:agradecimientos|índice|indice|contenido|tabla\s+de\s+contenidos|lista\s+de\s+tablas)\b",
]

INLINE_SECTION_RE = re.compile(
    r"^(?P<key>resumen|abstract)\s*[—–:.\-]\s*(?P<body>.+)$", re.I)

# Palabras clave para localizar cada campo cuando no hay encabezado explícito.
PATTERNS = {
    "objetivo": [
        r"\bobjetiv\w*", r"\bprop[oó]sito\w*", r"\bfinalidad\b",
        r"\b(?:se\s+)?propone\b", r"\b(se\s+)?plantea\b", r"\bpretende\b",
        r"\bbusca\b", r"\btiene\s+como\s+(?:objetivo|fin|prop[oó]sito)\b",
        r"\baims?\b", r"\bpurpose\b", r"\bgoal\b",
    ],
    "metodologia": [
        r"\bmetodolog\w*", r"\bm[ée]tod\w*", r"\bdise[nñ]o\b", r"\benfoque\b",
        r"\btipo\s+de\s+(?:estudio|investigaci[oó]n)\b", r"\bt[ée]cnica\w*",
        r"\binstrumento\w*", r"\bprocedimiento\w*", r"\ban[áa]lisis\b",
        r"\bmuestreo\b", r"\bentrevista\w*", r"\bcuestionario\w*", r"\bencuesta\w*",
        r"\bexperimento\w*", r"\bestudio\s+(?:de\s+caso|longitudinal|transversal|exploratorio|descriptivo)\b",
        r"\bse\s+(?:aplic|realiz|emple|utiliz|implement)\w*\b", r"\bmethod\w*",
    ],
    "muestra": [
        r"\bmuestra\b", r"\bpoblaci[oó]n\b", r"\bparticipantes?\b", r"\bsujetos?\b",
        r"\bconformad\w*\s+por\b", r"\bintegrad\w*\s+por\b",
        r"\bseleccionad\w*\b", r"\bN\s*=\s*\d+\b",
        r"\b(?:personas|participantes|sujetos|estudiantes|alumnos|pacientes|docentes|profesores|"
        r"empresas|organizaciones|instituciones|casos|documentos|art[ií]culos|registros|"
        r"observaciones|nodos|encuestas|respuestas|trabajadores|ni[nñ]os|adultos|mujeres|hombres|"
        r"usuarios|bibliotecas|escuelas|universidades|clientes|organismos)\b",
        r"\b\d+(?:[.,]\d+)?\s*(?:de\s+)?(?:personas|participantes|sujetos|estudiantes|alumnos|"
        r"pacientes|docentes|profesores|empresas|casos|documentos|art[ií]culos|encuestas|respuestas|"
        r"usuarios|bibliotecas|escuelas|universidades|clientes)\b",
        r"\b(?:muestra|poblaci[oó]n)\b.{0,60}\b\d+\b",
        r"\bsample\b", r"\bpopulation\b",
    ],
    "resultados": [
        r"\bresultad\w*", r"\bhallazg\w*", r"\bse\s+encontr\w*", r"\bse\s+obtuvo\b",
        r"\bse\s+evidenci\w*", r"\bmostr\w*", r"\bindic\w*", r"\brevel\w*",
        r"\bconclu\w*", r"\bincrement\w*", r"\bdisminu\w*", r"\breduj\w*",
        r"\bmejor\w*", r"\bsignificativ\w*", r"\bp\s*[<>=]\s*0?[.,]?\d+",
        r"\b\d+(?:[.,]\d+)?\s*%", r"\bfindings?\b",
    ],
}

CAMPOS = ("objetivo", "metodologia", "muestra", "resultados")
ETIQUETAS = {
    "titulo": "Nombre del artículo",
    "autores": "Autores",
    "fecha": "Fecha",
    "objetivo": "Objetivo",
    "metodologia": "Metodología",
    "muestra": "Muestra o población",
    "resultados": "Resultados",
}

NO_DETECTADO = "No detectado automáticamente"
MAX_SENTENCES = 3
MAX_CHARS = 700


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _sentences(text):
    """Divide en frases sin romper decimales ni comparaciones como 'p < 0,05'."""
    t = _clean(text)
    t = re.sub(r"(?<=[A-Za-z ÁÉÍÓÚÜÑáéíóúüñ])\.(?=[a-záéíóúñ])", "", t)  # abreviaturas
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÜÑ0-9\"“(])", t)
    return [_clean(p) for p in parts if len(_clean(p)) >= 25]


def _truncate(text, max_chars=MAX_CHARS):
    text = _clean(text)
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    last = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[:last + 1] if last > max_chars * 0.6 else cut.rstrip(" ,;:") + "…")


def _join_sentences(sentences):
    out = []
    total = 0
    for s in sentences[:MAX_SENTENCES]:
        if total + len(s) > MAX_CHARS and out:
            break
        out.append(s)
        total += len(s) + 1
    return " ".join(out)


def _heading_key(line):
    """Devuelve la clave de sección de una línea, o None."""
    raw = line.strip()
    if not raw or len(raw) > 90:
        return None
    # Quita numeración tipo "2.3. ", "II) " o "1 - " (sin comer iniciales como "Muestra")
    candidate = re.sub(r"^\s*(?:\d+(?:\.\d+)*|[IVXLCDM]{1,6})(?=\s|[.):-])\s*[.)-]?\s*", "", raw)
    candidate = candidate.strip(" :.\t")
    if not (2 < len(candidate) <= 80):
        return None
    low = candidate.lower()
    for key, patterns in SECTION_KEYWORDS.items():
        for pattern in patterns:
            if re.match(pattern, low):
                return key
    for pattern in CLOSING_KEYWORDS:
        if re.match(pattern, low):
            return "close"
    return None


def split_sections(page_texts):
    """Devuelve {sección: texto}. Reconoce encabezados y resúmenes en una línea."""
    sections = {}
    current = None
    for page in page_texts or []:
        for line in (page or "").splitlines():
            raw = _clean(line)
            if not raw:
                continue
            inline = INLINE_SECTION_RE.match(raw)
            if inline:
                current = inline.group("key").lower()
                sections.setdefault(current, []).append(inline.group("body"))
                continue
            key = _heading_key(raw)
            if key:
                current = None if key == "close" else key
                sections.setdefault(current, []) if current else None
                continue
            if current:
                sections[current].append(raw)
    return {k: _truncate(" ".join(v)) for k, v in sections.items() if v}


def _pick(text, patterns, limit=MAX_SENTENCES):
    """Selecciona las frases más informativas, conservando el orden del texto."""
    matches = []
    for idx, sentence in enumerate(_sentences(text)):
        score = sum(len(re.findall(p, sentence, re.I)) for p in patterns)
        if score:
            matches.append((score, idx, sentence))
    if not matches:
        return ""
    top = max(score for score, _, _ in matches)
    threshold = max(1, (top + 1) // 2)  # descarta frases débiles
    best = [item for item in matches if item[0] >= threshold]
    best = sorted(best, key=lambda item: (-item[0], item[1]))[:limit]
    return _join_sentences([s for _, _, s in sorted(best, key=lambda item: item[1])])


def _field_value(sections, key):
    """Busca el campo en su sección, luego en el resumen y finalmente en todo."""
    patterns = PATTERNS[key]
    limit = 2 if key == "muestra" else MAX_SENTENCES
    if sections.get(key):
        direct = _pick(sections[key], patterns, limit=limit)
        if direct:
            return direct, f"Sección «{key}»"
        return _truncate(sections[key]), f"Sección «{key}»"
    if sections.get("resumen"):
        found = _pick(sections["resumen"], patterns, limit=limit)
        if found:
            return found, "Resumen/abstract"
    return "", ""


def build_resumen(full_text, page_texts=None, citation_fields=None):
    """Devuelve el resumen estructurado listo para mostrar o copiar."""
    fields = citation_fields or {}
    text = full_text or ""
    sections = split_sections(page_texts or [text])
    all_text = _truncate(text, 20000)

    titulo = _clean(fields.get("titulo")) or ""
    autores = fields.get("autores") or []
    if isinstance(autores, str):
        autores = [a for a in autores.splitlines() if _clean(a)]
    autores_str = ", ".join(_clean(a) for a in autores if _clean(a))
    fecha = _clean(fields.get("fecha")) or _clean(fields.get("anio")) or ""

    valores = {"titulo": titulo, "autores": autores_str, "fecha": fecha}
    origenes = {
        "titulo": "Ficha bibliográfica" if titulo else NO_DETECTADO,
        "autores": "Ficha bibliográfica" if autores_str else NO_DETECTADO,
        "fecha": "Ficha bibliográfica" if fecha else NO_DETECTADO,
    }

    for key in CAMPOS:
        value, origin = _field_value(sections, key)
        if not value:
            limit = 2 if key == "muestra" else MAX_SENTENCES
            value, origin = _pick(all_text, PATTERNS[key], limit=limit), "Texto completo"
        valores[key] = value or NO_DETECTADO
        origenes[key] = origin or NO_DETECTADO

    lines = [f"{ETIQUETAS[k]}: {valores[k] or NO_DETECTADO}" for k in ETIQUETAS]
    return {
        **valores,
        "origenes": origenes,
        "etiquetas": ETIQUETAS,
        "texto": "\n".join(lines),
        "campos_detectados": sum(1 for k in ETIQUETAS if valores[k] != NO_DETECTADO),
    }
