import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { analyzePdf } from "../api";

export default function Home() {
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  const handleChange = (e) => {
    setFile(e.target.files[0] || null);
    setError(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file) {
      setError("Selecciona un archivo PDF.");
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("El archivo debe tener extensión .pdf");
      return;
    }
    setLoading(true);
    setError(null);
    const formData = new FormData();
    formData.append("pdf", file);
    try {
      const data = await analyzePdf(formData);
      navigate(`/resultado/${data.rid || crypto.randomUUID()}`, {
        state: { result: data },
      });
    } catch (err) {
      setError(err.message || "No se pudo analizar el PDF.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="glass glass--home">
      <div className="logos" aria-label="Instituciones">
        <LogoItem
          src="/static/logo_unca (2).png"
          alt="Universidad Nacional de Catamarca"
          label="UNCA"
        />
        <LogoItem src="/static/logo_info.png" alt="Licenciatura en Informática" label="Informática" />
        <LogoItem src="/static/logo_lides.png" alt="LIDES - Laboratorio de Investigación y Desarrollo de Software" label="LIDES" />
      </div>

      <div className="glass-top">
        <span className="pill">Hasta 25 MB</span>
      </div>

      <h1 className="display">
        <span>Extrae</span>
        <b>Texto y tablas</b>
        <span>de cualquier</span>
        <b>PDF</b>
      </h1>

      <p className="lede">
        Resumen del artículo, ficha APA y palabras clave
      </p>

      {error && (
        <div className="flash" role="alert">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="form">
        <label className="dropzone">
          <input
            type="file"
            name="pdf"
            accept="application/pdf,.pdf"
            required
            onChange={handleChange}
          />
          <span className="dz-title" id="dz-name">
            {file ? file.name : "Elegir archivo PDF"}
          </span>
          <span className="dz-hint">Haz clic o arrastra el archivo aquí</span>
        </label>

        <div className="glass-foot">
          <span>Solo archivos PDF</span>
          <button type="submit" className="go" disabled={loading}>
            {loading ? "Analizando..." : "Analizar "}
          </button>
          <a className="right link" href="/biblioteca">
            Biblioteca
          </a>
        </div>
      </form>

      <p className="muted small" style={{ marginTop: "1rem", textAlign: "center" }}>
        O usa la API: <code>POST /api/analyze</code>
      </p>
    </section>
  );
}

function LogoItem({ src, alt, label }) {
  return (
    <figure className="logo-item" key={label}>
      <img src={src} alt={alt} title={alt} />
    </figure>
  );
}
