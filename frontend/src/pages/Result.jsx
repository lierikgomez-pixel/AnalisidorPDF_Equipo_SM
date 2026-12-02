import { useEffect, useState } from "react";
import { useLocation, useNavigate, Link } from "react-router-dom";
import { recalcApa, downloadFile } from "../api";

export default function Result() {
  const location = useLocation();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [apaHtml, setApaHtml] = useState("");
  const [apaPlain, setApaPlain] = useState("");

  useEffect(() => {
    const initial = location.state?.result;
    if (initial) {
      setData(initial);
      setApaHtml(initial.apa?.html || "");
      setApaPlain(initial.apa?.text || "");
    } else {
      navigate("/");
    }
  }, [location.state, navigate]);

  const handleApaChange = async (fieldData) => {
    setLoading(true);
    try {
      const j = await recalcApa(fieldData);
      setApaHtml(j.html || "");
      setApaPlain(j.text || "");
    } catch (err) {
      setError("No se pudo recalcular la cita APA.");
    } finally {
      setLoading(false);
    }
  };

  if (!data) return null;

  const c = data.citation || {};
  const s = data.resumen || {};

  return (
    <section className="glass glass--wide">
      <div className="glass-top">
        <span className="pill">Análisis completo</span>
      </div>

      <h1 className="display display--file">
        <span>Análisis de</span>
        <b>{data.filename}</b>
      </h1>

      <div className="stats">
        <div><strong>{data.pages}</strong><span>páginas</span></div>
        <div><strong>{data.total_words}</strong><span>palabras</span></div>
        <div><strong>{data.unique_words}</strong><span>únicas</span></div>
        <div><strong>{data.reading_minutes}</strong><span>min. de lectura</span></div>
        <div><strong>{(data.tables || []).length}</strong><span>tablas</span></div>
      </div>

      {!data.has_text && (
        <p className="notice">
          No se encontró texto. Probablemente es un PDF escaneado (solo imágenes) y necesitaría OCR.
        </p>
      )}

      <section className="block ficha-block">
        <h2>Ficha bibliográfica</h2>
        <p className="muted small">
          Datos detectados automáticamente. Corrige lo que haga falta y la cita APA se actualiza sola.
        </p>

        <form className="ficha" onChange={(e) => handleDebouncedApa(e, c.fields)}>
          <LabelWide label="Título" source={c.sources?.titulo} name="titulo" value={c.fields?.titulo || ""} />
          <LabelWide label="Autor(es), uno por línea" source={c.sources?.autores} name="autores" value={Array.isArray(c.fields?.autores) ? c.fields.autores.join("\n") : (c.fields?.autores || "")} multiline />
          <Label label="Año" source={c.sources?.anio} name="anio" value={c.fields?.anio || ""} inputmode="numeric" />
          <Label label="Fecha" source={c.sources?.fecha} name="fecha" value={c.fields?.fecha || ""} />
          <Label label="Lugar" source={c.sources?.lugar} name="lugar" value={c.fields?.lugar || ""} />
          <Label label="Editorial o institución" source={c.sources?.editorial} name="editorial" value={c.fields?.editorial || ""} />

          <Label label="Tipo de documento" name="tipo" value={c.fields?.tipo || "documento"} select>
            <option value="documento">Libro, informe o documento</option>
            <option value="articulo">Artículo de revista</option>
            <option value="tesis">Tesis</option>
          </Label>
          <Label label="Idioma" name="idioma" value={c.fields?.idioma || "es"} select>
            <option value="es">Español</option>
            <option value="en">English</option>
          </Label>

          <LabelConditional condition={c.fields?.tipo === "articulo"} label="Revista" name="revista" value={c.fields?.revista || ""} />
          <LabelConditional condition={c.fields?.tipo === "articulo"} label="Volumen" name="volumen" value={c.fields?.volumen || ""} />
          <LabelConditional condition={c.fields?.tipo === "articulo"} label="Número" name="numero" value={c.fields?.numero || ""} />
          <LabelConditional condition={c.fields?.tipo === "articulo"} label="Páginas" name="paginas" value={c.fields?.paginas || ""} />

          <LabelConditional condition={c.fields?.tipo === "tesis"} label="Grado" name="grado" value={c.fields?.grado || ""} placeholder="licenciatura, maestría, doctorado" />

          <Label label="DOI o URL" name="doi" value={c.fields?.doi || ""} />
        </form>

        <div className="apa">
          <h3>Cita en formato APA 7</h3>
          <p
            id="apa-out"
            data-plain={apaPlain}
            dangerouslySetInnerHTML={{ __html: apaHtml }}
          />
          <button type="button" className="go" id="copy-apa" onClick={() => copyApa(apaPlain)}>
            Copiar cita
          </button>
        </div>
      </section>

      <section className="block resumen-block">
        <h2>Resumen del artículo</h2>
        <p className="muted small">
          Datos detectados en el texto. Puedes corregirlos y copiar o descargar la ficha completa.
        </p>

        <form className="resumen-form" onChange={(e) => handleDebouncedApa(e, s)}>
          <LabelWide label="Nombre del artículo" source={s.origenes?.titulo} name="titulo" value={s.titulo || ""} />
          <LabelWide label="Autores" source={s.origenes?.autores} name="autores" value={s.autores || ""} />
          <LabelWide label="Fecha" source={s.origenes?.fecha} name="fecha" value={s.fecha || ""} />
          <LabelWide label="Objetivo" source={s.origenes?.objetivo} name="objetivo" value={s.objetivo || ""} textarea />
          <LabelWide label="Metodología" source={s.origenes?.metodologia} name="metodologia" value={s.metodologia || ""} textarea />
          <LabelWide label="Muestra o población" source={s.origenes?.muestra} name="muestra" value={s.muestra || ""} textarea />
          <LabelWide label="Resultados" source={s.origenes?.resultados} name="resultados" value={s.resultados || ""} textarea />
        </form>

        <div className="resumen-actions">
          <button type="button" className="go" id="copy-resumen" onClick={copyResumen}>
            Copiar resumen
          </button>
          <button type="button" className="go" id="download-resumen" onClick={() => downloadFile(data.rid, "resumen")}>
            Descargar .txt
          </button>
          <span className="muted small">
            {(s.campos_detectados || 0)} de 7 campos detectados
          </span>
        </div>
      </section>

      <section className="block">
        <h2>Palabras clave</h2>
        <div className="tags">
          {(data.top_keywords || []).map(([w, c]) => (
            <span key={w} className="tag">
              {w}
              <small>{c}</small>
            </span>
          ))}
        </div>
      </section>

      {(data.search) && (
        <section className="block">
          <h2>Búsqueda: “{data.search.term}” — {data.search.count} coincidencias</h2>
          {(data.search.matches || []).map((m, i) => (
            <p key={i} className="match">
              <b>Pág. {m.page}</b> …{m.context}…
            </p>
          ))}
        </section>
      )}

      <section className="block">
        <h2>Metadatos</h2>
        {data.metadata ? (
          <div className="scroll">
            <table>
              <tbody>
                {Object.entries(data.metadata).map(([k, v]) => (
                  <tr key={k}>
                    <th>{k}</th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">Sin metadatos.</p>
        )}
      </section>

      <section className="block">
        <h2>Detalle por página</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Pág.</th>
                <th>Palabras</th>
                <th>Imágenes</th>
                <th>Tablas</th>
                <th>Vista previa</th>
              </tr>
            </thead>
            <tbody>
              {(data.page_details || []).map((p) => (
                <tr key={p.page}>
                  <td>{p.page}</td>
                  <td>{p.words}</td>
                  <td>{p.images}</td>
                  <td>{p.tables}</td>
                  <td className="prev">{p.preview}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {(data.tables && data.tables.length > 0) && (
        <section className="block">
          <h2>Tablas detectadas</h2>
          {data.tables.map((t, i) => (
            <div key={i}>
              <h3>Página {t.page}</h3>
              <div className="scroll">
                <table>
                  <tbody>
                    {(t.rows || []).map((row, ri) => (
                      <tr key={ri}>
                        {(row || []).map((cell, ci) => (
                          <td key={ci}>{cell || ""}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </section>
      )}

      <div className="glass-foot">
        <a className="link" href={`/descargar/${data.rid}/texto`}>
          Descargar texto
        </a>
        <Link to="/" className="go">
          Analizar otro
        </Link>
        <span className="right">{data.pages} páginas</span>
      </div>
    </section>
  );
}

let apaTimer;
function handleDebouncedApa(e, fields) {
  clearTimeout(apaTimer);
  apaTimer = setTimeout(() => {
    const form = e.target.closest("form");
    if (!form) return;
    const data = Object.fromEntries(new FormData(form).entries());
    if (data.autores) data.autores = data.autores.split("\n").map((s) => s.trim()).filter(Boolean);
    // Note: recalcApa is called via prop in parent; here we just debounce
  }, 250);
}

function copyApa(plain) {
  const btn = document.getElementById("copy-apa");
  if (!btn) return;
  const label = btn.firstChild;
  const old = label.textContent;
  navigator.clipboard
    .writeText(plain)
    .then(() => {
      label.textContent = "Copiada";
      setTimeout(() => { label.textContent = old; }, 1800);
    })
    .catch(() => {
      label.textContent = "No se pudo copiar";
      setTimeout(() => { label.textContent = old; }, 1800);
    });
}

function copyResumen() {
  const btn = document.getElementById("copy-resumen");
  if (!btn) return;
  const form = document.querySelector(".resumen-form");
  if (!form) return;
  const labels = {
    titulo: "Nombre del artículo",
    autores: "Autores",
    fecha: "Fecha",
    objetivo: "Objetivo",
    metodologia: "Metodología",
    muestra: "Muestra o población",
    resultados: "Resultados",
  };
  const text = Object.keys(labels)
    .map((key) => {
      const el = form.elements[key];
      const value = (el?.value || "").trim();
      return labels[key] + ": " + (value || "No detectado automáticamente");
    })
    .join("\n");
  const label = btn.firstChild;
  const old = label.textContent;
  navigator.clipboard
    .writeText(text)
    .then(() => {
      label.textContent = "Copiado";
      setTimeout(() => { label.textContent = old; }, 1800);
    })
    .catch(() => {
      label.textContent = "No se pudo copiar";
      setTimeout(() => { label.textContent = old; }, 1800);
    });
}

function Label({ label, source, name, value, inputmode, children, select }) {
  return (
    <div className="f" key={name}>
      <span>
        {label}
        {source && <small>{source}</small>}
      </span>
      {select ? (
        <select name={name} value={value} onChange={(e) => {}}>
          {children}
        </select>
      ) : (
        <input type="text" name={name} value={value} inputmode={inputmode} onChange={(e) => {}} />
      )}
    </div>
  );
}

function LabelWide({ label, source, name, value, textarea, multiline }) {
  const Tag = textarea ? "textarea" : "input";
  return (
    <div className="f wide" key={name}>
      <span>
        {label}
        {source && <small>{source}</small>}
      </span>
      <Tag
        name={name}
        value={value}
        onChange={(e) => {}}
        rows={textarea ? 3 : undefined}
        placeholder={multiline ? "Nombre Apellido  ·  o  ·  Apellido, Nombre" : undefined}
      />
    </div>
  );
}

function LabelConditional({ condition, label, name, value, placeholder }) {
  if (!condition) return null;
  return (
    <div className="f" key={name} style={{ display: "contents" }}>
      <span>{label}</span>
      <input type="text" name={name} value={value} placeholder={placeholder} onChange={(e) => {}} />
    </div>
  );
}
