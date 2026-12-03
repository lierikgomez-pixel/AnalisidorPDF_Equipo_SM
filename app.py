import os
import threading
from datetime import datetime

from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, Response, send_file, send_from_directory, url_for)
from werkzeug.utils import secure_filename

import storage
from analyzer import analyze_pdf
from citation import format_apa

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Logos institucionales. Se muestra el primero que exista en static/ de cada grupo:
# basta con reemplazar el archivo para cambiar el logo, sin tocar las plantillas.
LOGO_GROUPS = [
    ("UNCA", ["logo_unca.png", "logo_unca (2).png"],
     "Universidad Nacional de Catamarca"),
    ("Informática", ["logo_info.png"],
     "Licenciatura en Informática"),
    ("LIDES", ["logo_lides.png", "logo_lides.jpg", "logo_lides.jpeg",
               "WhatsApp Image 2026-08-27 at 3.23.47 PM.jpeg"],
     "Laboratorio de Investigación y Desarrollo de Software (LIDES)"),
]

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "cambia-esta-clave")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB

# Caché en memoria: los datos completos también viven en disco (storage.py),
# así que un resultado sigue disponible aunque se reinicie el servidor.
RESULTS = {}

# Un solo PDF se analiza a la vez: pdfplumber puede consumir bastante memoria
# con documentos largos y varias peticiones simultáneas agotaban el equipo.
ANALYSIS_LOCK = threading.Lock()


@app.template_filter("fecha")
def fecha_filter(value):
    """Formatea una fecha ISO como '03/12/2026 14:05'."""
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return value


@app.template_filter("tamano")
def tamano_filter(value):
    """Tamaño legible (B, KB, MB)."""
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


@app.context_processor
def inject_logos():
    """Expone los logos disponibles a todas las plantillas."""
    logos = []
    for label, filenames, alt in LOGO_GROUPS:
        for filename in filenames:
            if os.path.isfile(os.path.join(app.static_folder, filename)):
                logos.append({
                    "label": label,
                    "alt": alt,
                    "src": url_for("static", filename=filename),
                })
                break
    return {"institutional_logos": logos}


def is_pdf(filename):
    return filename.lower().endswith(".pdf")


def save_and_analyze(file, term):
    """Guarda el PDF, lo analiza y persiste el resultado.

    El análisis se hace de uno en uno y, si el mismo archivo ya está en la
    biblioteca, se reutiliza en lugar de analizarlo otra vez.
    """
    original = file.filename
    doc_id, path, digest = storage.save_upload(file, original)
    try:
        with ANALYSIS_LOCK:
            existing = storage.find_by_hash(digest)
            if existing:
                data = storage.get_document(existing["id"])
                if data is not None:
                    storage.delete_document(doc_id)  # copia idéntica: no se guarda
                    data["rid"] = existing["id"]
                    data["id"] = existing["id"]
                    data["filename"] = existing["filename"]
                    RESULTS[existing["id"]] = data
                    return existing["filename"], data

            data = analyze_pdf(path, search_term=term, filename=original)
            entry = storage.record(doc_id, original, path, data, digest=digest)
    except Exception:
        storage.delete_document(doc_id)  # no dejar archivos huérfanos
        raise
    data["rid"] = doc_id
    data["id"] = doc_id
    data["filename"] = entry["filename"]
    RESULTS[doc_id] = data
    return entry["filename"], data


def get_analysis(rid):
    """Busca el análisis en memoria y, si no está, en disco."""
    data = RESULTS.get(rid)
    if data is None:
        data = storage.get_document(rid)
        if data is not None:
            RESULTS[rid] = data
    return data


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analizar", methods=["POST"])
def analizar():
    file = request.files.get("pdf")
    term = request.form.get("term", "")
    if not file or file.filename == "":
        flash("Selecciona un archivo PDF.")
        return redirect(url_for("index"))
    if not is_pdf(file.filename):
        flash("El archivo debe tener extensión .pdf")
        return redirect(url_for("index"))
    try:
        _, data = save_and_analyze(file, term)
    except Exception as e:
        flash(f"No se pudo analizar el PDF: {e}")
        return redirect(url_for("index"))

    return redirect(url_for("resultado", rid=data["rid"]))


@app.route("/biblioteca")
def biblioteca():
    """Gestor de archivos: documentos analizados y guardados."""
    query = request.args.get("q", "").strip()
    orden = request.args.get("orden", "recent")
    if orden not in ("recent", "oldest", "name", "size"):
        orden = "recent"
    docs = storage.list_documents(query=query, sort=orden)
    return render_template(
        "biblioteca.html", docs=docs, q=query, orden=orden,
        stats=storage.stats())


@app.route("/biblioteca/<rid>/eliminar", methods=["POST"])
def eliminar_documento(rid):
    if storage.delete_document(rid):
        RESULTS.pop(rid, None)
        flash("Documento eliminado de la biblioteca.")
    else:
        flash("El documento no existe o ya fue eliminado.")
    return redirect(url_for("biblioteca", q=request.form.get("q", ""),
                            orden=request.form.get("orden", "recent")))


@app.route("/biblioteca/<rid>/renombrar", methods=["POST"])
def renombrar_documento(rid):
    nuevo = request.form.get("nombre", "").strip()
    if not nuevo:
        flash("Escribe un nombre para el documento.")
    elif storage.rename_document(rid, nuevo):
        RESULTS.pop(rid, None)
        flash("Nombre actualizado.")
    else:
        flash("El documento no existe.")
    return redirect(url_for("biblioteca", q=request.form.get("q", ""),
                            orden=request.form.get("orden", "recent")))


@app.route("/resultado/<rid>")
def resultado(rid):
    data = get_analysis(rid)
    if not data:
        flash("El resultado ya no está disponible. Revisa la biblioteca.")
        return redirect(url_for("biblioteca"))
    return render_template("result.html", d=data, rid=rid)


@app.route("/descargar/<rid>/texto")
def descargar_texto(rid):
    data = get_analysis(rid)
    if not data:
        return redirect(url_for("biblioteca"))
    name = secure_filename(f"{data['filename']}.txt") or "texto.txt"
    return Response(
        data.get("full_text", ""), mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={name}"})


@app.route("/descargar/<rid>/resumen")
def descargar_resumen(rid):
    data = get_analysis(rid)
    if not data:
        return redirect(url_for("biblioteca"))
    resumen = data.get("resumen", {})
    name = secure_filename(f"resumen_{data['filename']}.txt") or "resumen.txt"
    return Response(
        resumen.get("texto", ""), mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={name}"})


@app.route("/descargar/<rid>/pdf")
def descargar_pdf(rid):
    """Descarga el PDF original; con ?inline=1 se abre en el navegador."""
    path = storage.pdf_path(rid)
    entry = storage.get_entry(rid)
    if not path or not entry:
        abort(404)
    inline = request.args.get("inline") in ("1", "true", "yes")
    return send_file(path, mimetype="application/pdf", as_attachment=not inline,
                     download_name=entry["filename"])


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    """Uso: curl -F pdf=@archivo.pdf -F term=palabra http://localhost:5000/api/analyze"""
    file = request.files.get("pdf")
    if not file or not is_pdf(file.filename or ""):
        return jsonify(error="Envía un archivo PDF en el campo 'pdf'."), 400
    try:
        _, data = save_and_analyze(file, request.form.get("term", ""))
    except Exception as e:
        return jsonify(error=str(e)), 422
    payload = dict(data)
    payload.pop("full_text", None)  # respuesta ligera; el texto completo queda en disco
    return jsonify(payload)


@app.route("/api/apa", methods=["POST"])
def api_apa():
    """Recalcula la cita APA a partir de los campos editados en la ficha."""
    data = request.get_json(silent=True) or {}
    return jsonify(format_apa(data))


# ── API del gestor de archivos ─────────────────────────────
@app.route("/api/documents")
def api_documents():
    """Lista los documentos guardados. Acepta ?q=texto y ?orden=recent|oldest|name|size."""
    query = request.args.get("q", "").strip()
    orden = request.args.get("orden", "recent")
    docs = storage.list_documents(query=query, sort=orden)
    return jsonify(documents=docs, count=len(docs), stats=storage.stats())


@app.route("/api/documents/<rid>")
def api_document(rid):
    data = get_analysis(rid)
    if not data:
        return jsonify(error="Documento no encontrado."), 404
    return jsonify(data)


@app.route("/api/documents/<rid>", methods=["PATCH"])
def api_document_rename(rid):
    payload = request.get_json(silent=True) or {}
    nombre = (payload.get("nombre") or payload.get("filename") or "").strip()
    if not nombre:
        return jsonify(error="Falta el campo 'nombre'."), 400
    entry = storage.rename_document(rid, nombre)
    if not entry:
        return jsonify(error="Documento no encontrado."), 404
    RESULTS.pop(rid, None)
    return jsonify(document=entry)


@app.route("/api/documents/<rid>", methods=["DELETE"])
def api_document_delete(rid):
    if not storage.delete_document(rid):
        return jsonify(error="Documento no encontrado."), 404
    RESULTS.pop(rid, None)
    return jsonify(deleted=rid)


@app.route("/api/documents/<rid>/file")
def api_document_file(rid):
    path = storage.pdf_path(rid)
    entry = storage.get_entry(rid)
    if not path or not entry:
        return jsonify(error="Documento no encontrado."), 404
    inline = request.args.get("inline") in ("1", "true", "yes")
    return send_file(path, mimetype="application/pdf", as_attachment=not inline,
                     download_name=entry["filename"])


@app.errorhandler(413)
def too_large(_):
    flash("El archivo supera el límite de 25 MB.")
    return redirect(url_for("index"))


# ── React SPA ──────────────────────────────────────────────
# Sirve los assets buildados de Vite y, para cualquier ruta no-API,
# devuelve el index.html de React (routing del lado del cliente).
DIST_DIR = os.path.join(BASE_DIR, "static", "dist")


@app.route("/dist/<path:filename>")
def spa_assets(filename):
    return send_from_directory(DIST_DIR, filename)


@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def spa_catchall(path):
    index_path = os.path.join(DIST_DIR, "index.html")
    if os.path.isfile(index_path):
        return send_from_directory(DIST_DIR, "index.html")
    return render_template("index.html")


if __name__ == "__main__":
    app.run(debug=True)
