const API_BASE_KEY = 'sealbench_api_base';

export function getApiBase() {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get('api');
    if (fromQuery && fromQuery.trim()) {
      const cleaned = fromQuery.trim().replace(/\/+$/, '');
      localStorage.setItem(API_BASE_KEY, cleaned);
      return cleaned;
    }
    const saved = localStorage.getItem(API_BASE_KEY);
    if (saved && saved.trim()) return saved.trim().replace(/\/+$/, '');
  } catch {
    // ignore
  }
  const envBase = import.meta.env.VITE_API_BASE;
  if (envBase && envBase.trim()) return envBase.trim().replace(/\/+$/, '');
  return '/api';
}

export function setApiBase(url) {
  try {
    if (url && url.trim()) {
      localStorage.setItem(API_BASE_KEY, url.trim().replace(/\/+$/, ''));
    } else {
      localStorage.removeItem(API_BASE_KEY);
    }
  } catch {
    // ignore
  }
}

export async function fetchHealth() {
  const res = await fetch(`${getApiBase()}/health`);
  if (!res.ok) throw new Error(`Health check failed (${res.status})`);
  return res.json();
}

export async function fetchMethods() {
  const res = await fetch(`${getApiBase()}/methods`);
  if (!res.ok) throw new Error(`Methods fetch failed (${res.status})`);
  return res.json();
}

/**
 * Stream NDJSON progress events from POST /analyze/stream.
 */
export async function analyzeImageStream(
  { file, referenceFile, expectedMessage, qaJson, runStressOnDetected },
  onEvent,
  signal
) {
  const form = new FormData();
  form.append('image', file);
  if (referenceFile) form.append('reference_image', referenceFile);
  if (expectedMessage && expectedMessage.trim()) {
    form.append('expected_message', expectedMessage.trim());
  }
  if (qaJson && qaJson.trim()) {
    form.append('qa_json', qaJson.trim());
  }
  if (runStressOnDetected) {
    form.append('run_stress_on_detected', 'true');
  }

  const res = await fetch(`${getApiBase()}/analyze/stream`, {
    method: 'POST',
    body: form,
    signal,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finalResult = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';
    for (const line of lines) {
      if (!line.trim()) continue;
      const evt = JSON.parse(line);
      if (evt.type === 'error') {
        throw new Error(evt.message || 'Analysis failed on server.');
      }
      if (onEvent) onEvent(evt);
      if (evt.step === 'complete' && evt.result) {
        finalResult = evt.result;
      }
    }
  }

  if (!finalResult) {
    throw new Error('Analysis stream ended without a final result.');
  }
  return finalResult;
}

export async function downloadMarkdownReport(result) {
  const res = await fetch(`${getApiBase()}/report/markdown`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(result),
  });
  if (!res.ok) throw new Error('Could not generate Markdown report.');
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `sealbench-report-${String(result.analysis_id || 'result').slice(0, 8)}.md`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function downloadJsonReport(result) {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `sealbench-report-${String(result.analysis_id || 'result').slice(0, 8)}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function generateSampleWatermarked(file, method = 'dwtDct', message = 'sealtest') {
  const form = new FormData();
  form.append('image', file);
  form.append('method', method);
  form.append('message', message);
  const res = await fetch(`${getApiBase()}/demo/watermark`, { method: 'POST', body: form });
  if (!res.ok) {
    let detail = `Sample generation failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  const blob = await res.blob();
  return new File([blob], `sample-${method}-${message}.png`, { type: 'image/png' });
}
