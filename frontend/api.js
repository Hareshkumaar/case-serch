const API_BASE = '';

async function fetchSamples() {
  const res = await fetch(`${API_BASE}/samples`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.samples || [];
}

async function uploadCaseFile(file) {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API_BASE}/upload`, { method: 'POST', body: fd });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Could not read uploaded file.');
  return data;
}

async function analyzeCase(payload) {
  const res = await fetch(`${API_BASE}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Analysis failed. Please try again.');
  return data;
}
