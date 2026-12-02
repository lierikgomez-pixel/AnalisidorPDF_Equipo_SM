import os
import uuid

from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   Response, send_from_directory, url_for)
from werkzeug.utils import secure_filename

from analyzer import analyze_pdf
from citation import format_apa

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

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

# Resultados en memoria (suficiente para desarrollo/uso local)
RESULTS = {}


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
    name = secure_filename(file.filename)
    path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}_{name}")
    file.save(path)
    try:
        return name, analyze_pdf(path, search_term=term, filename=name)
    finally:
        os.remove(path)  # no conservamos el archivo subido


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
        name, data = save_and_analyze(file, term)
    except Exception as e:
        flash(f"No se pudo analizar el PDF: {e}")
        return redirect(url_for("index"))

    rid = uuid.uuid4().hex
    RESULTS[rid] = {"filename": name, **data}
    return redirect(url_for("resultado", rid=rid))


@app.route("/resultado/<rid>")
def resultado(rid):
    data = RESULTS.get(rid)
    if not data:
        flash("El resultado ya no está disponible. Sube el PDF de nuevo.")
        return redirect(url_for("index"))
    return render_template("result.html", d=data, rid=rid)


@app.route("/descargar/<rid>/texto")
def descargar_texto(rid):
    data = RESULTS.get(rid)
    if not data:
        return redirect(url_for("index"))
    return Response(
        data["full_text"], mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={data['filename']}.txt"})


@app.route("/descargar/<rid>/resumen")
def descargar_resumen(rid):
    data = RESULTS.get(rid)
    if not data:
        return redirect(url_for("index"))
    resumen = data.get("resumen", {})
    return Response(
        resumen.get("texto", ""), mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=resumen_{data['filename']}.txt"})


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
    data.pop("full_text", None)
    return jsonify(data)


@app.route("/api/apa", methods=["POST"])
def api_apa():
    """Recalcula la cita APA a partir de los campos editados en la ficha."""
    data = request.get_json(silent=True) or {}
    return jsonify(format_apa(data))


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
