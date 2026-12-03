"""Persistencia de los documentos analizados.

Estructura en disco:

    data/
    ├── index.json        # índice ligero para listar/buscar sin abrir cada PDF
    ├── documents/        # PDFs originales (<id>.pdf)
    └── results/          # análisis completos en JSON (<id>.json)

Todo el acceso pasa por un lock para que dos peticiones simultáneas no
corrompan el índice. Las escrituras son atómicas (archivo temporal + replace).
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.environ.get("PDF_ANALYZER_DATA") or os.path.join(BASE_DIR, "data")
DOCS_DIR = os.path.join(DATA_DIR, "documents")
RESULTS_DIR = os.path.join(DATA_DIR, "results")
INDEX_FILE = os.path.join(DATA_DIR, "index.json")

LOCK = threading.RLock()
SEARCH_CHARS = 8000


def _ensure_dirs():
    os.makedirs(DOCS_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)


_ensure_dirs()


def _now():
    """Fecha/hora local en ISO 8601, con zona horaria."""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _write_json(path, payload):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    os.replace(tmp, path)


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _load_index():
    items = _read_json(INDEX_FILE, [])
    return items if isinstance(items, list) else []


def _save_index(items):
    _write_json(INDEX_FILE, items)


def _result_path(doc_id):
    return os.path.join(RESULTS_DIR, f"{doc_id}.json")


def pdf_path(doc_id):
    """Ruta al PDF almacenado, o None si no existe."""
    path = os.path.join(DOCS_DIR, f"{doc_id}.pdf")
    return path if os.path.isfile(path) else None


def _clean_name(name):
    name = os.path.basename((name or "").strip()).replace("\\", "")
    return name[:200] or "documento.pdf"


def _sha256(path):
    """Hash del archivo para reconocer subidas repetidas."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_upload(file_storage, original_filename):
    """Guarda el PDF subido y devuelve (doc_id, ruta, hash)."""
    doc_id = uuid.uuid4().hex
    path = os.path.join(DOCS_DIR, f"{doc_id}.pdf")
    file_storage.save(path)
    return doc_id, path, _sha256(path)


def _entry_from(doc_id, filename, path, data, digest=None):
    resumen = data.get("resumen") or {}
    citation = (data.get("citation") or {}).get("fields") or {}
    autores = citation.get("autores") or []
    if isinstance(autores, (list, tuple)):
        autores_text = "; ".join(str(a).strip() for a in autores if str(a).strip())
    else:
        autores_text = str(autores)
    title = (resumen.get("titulo") or citation.get("titulo") or "").strip()
    if not title:
        title = os.path.splitext(filename)[0]
    full_text = (data.get("full_text") or "")[:SEARCH_CHARS]
    return {
        "id": doc_id,
        "rid": doc_id,
        "filename": filename,
        "title": title,
        "authors": autores_text or (resumen.get("autores") or ""),
        "year": citation.get("anio") or (resumen.get("fecha") or ""),
        "tipo": citation.get("tipo") or "documento",
        "pages": data.get("pages", 0),
        "words": data.get("total_words", 0),
        "size": os.path.getsize(path) if os.path.isfile(path) else 0,
        "has_text": bool(data.get("has_text")),
        "uploaded_at": _now(),
        "sha256": digest or "",
        "search": f"{filename} {title} {autores_text} {full_text}".lower(),
    }


def record(doc_id, original_filename, path, data, digest=None):
    """Guarda el análisis completo y añade/actualiza la entrada del índice."""
    filename = _clean_name(original_filename)
    result = dict(data)
    result["id"] = doc_id
    result["rid"] = doc_id
    result["filename"] = filename

    entry = _entry_from(doc_id, filename, path, result, digest=digest)

    with LOCK:
        _write_json(_result_path(doc_id), result)
        items = [i for i in _load_index() if i.get("id") != doc_id]
        items.append(entry)
        _save_index(items)
    return _public(entry)


def _public(entry):
    return {k: v for k, v in entry.items() if k != "search"}


def list_documents(query="", sort="recent"):
    """Lista el índice filtrado por texto y ordenado."""
    items = _load_index()
    q = (query or "").strip().lower()
    if q:
        terms = q.split()
        items = [
            item for item in items
            if all(t in (item.get("search") or "") for t in terms)
        ]
    if sort == "name":
        items.sort(key=lambda i: (i.get("title") or "").lower())
    elif sort == "oldest":
        items.sort(key=lambda i: i.get("uploaded_at") or "")
    elif sort == "size":
        items.sort(key=lambda i: i.get("size") or 0, reverse=True)
    else:  # recent
        items.sort(key=lambda i: i.get("uploaded_at") or "", reverse=True)
    return [_public(i) for i in items]


def get_document(doc_id):
    """Devuelve el análisis completo (con full_text) o None."""
    result = _read_json(_result_path(doc_id))
    if not isinstance(result, dict):
        return None
    entry = next((i for i in _load_index() if i.get("id") == doc_id), None)
    if entry:
        result.setdefault("id", doc_id)
        result.setdefault("rid", doc_id)
        result["size"] = entry.get("size", 0)
        result["uploaded_at"] = entry.get("uploaded_at")
    return result


def get_entry(doc_id):
    entry = next((i for i in _load_index() if i.get("id") == doc_id), None)
    return _public(entry) if entry else None


def find_by_hash(digest):
    """Devuelve la entrada de un documento ya analizado con el mismo contenido."""
    if not digest:
        return None
    for item in _load_index():
        if item.get("sha256") == digest and os.path.isfile(_result_path(item["id"])):
            return _public(item)
    return None


def rename_document(doc_id, new_name):
    """Cambia el nombre visible (el archivo en disco conserva el id)."""
    new_name = _clean_name(new_name)
    if not new_name.lower().endswith(".pdf"):
        new_name += ".pdf"
    with LOCK:
        items = _load_index()
        entry = next((i for i in items if i.get("id") == doc_id), None)
        if not entry:
            return None
        old_name = entry.get("filename") or ""
        old_stem = os.path.splitext(old_name)[0]
        if (entry.get("title") or "") in (old_name, old_stem):
            entry["title"] = os.path.splitext(new_name)[0]
        entry["filename"] = new_name
        if old_name:
            entry["search"] = (entry.get("search") or "").replace(old_name.lower(), new_name.lower())
        _save_index(items)
        result = _read_json(_result_path(doc_id))
        if isinstance(result, dict):
            result["filename"] = new_name
            _write_json(_result_path(doc_id), result)
    return _public(entry)


def delete_document(doc_id):
    """Borra el PDF, el análisis y la entrada del índice."""
    with LOCK:
        items = _load_index()
        kept = [i for i in items if i.get("id") != doc_id]
        removed = len(kept) != len(items)
        if removed:
            _save_index(kept)
    for path in (pdf_path(doc_id), _result_path(doc_id)):
        try:
            if path and os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass
    return removed


def stats():
    items = _load_index()
    return {
        "count": len(items),
        "size": sum(i.get("size") or 0 for i in items),
        "pages": sum(i.get("pages") or 0 for i in items),
    }
