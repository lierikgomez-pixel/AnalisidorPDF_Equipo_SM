export const API_BASE = "/api";

export async function analyzePdf(formData) {
  const res = await fetch(`${API_BASE}/analyze`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || "Error al analizar el PDF");
  }
  return res.json();
}

export async function recalcApa(data) {
  const res = await fetch(`${API_BASE}/apa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Error al recalcular la cita APA");
  return res.json();
}

export function downloadFile(rid, type) {
  window.location.href = `/descargar/${rid}/${type}`;
}
