const API = 'http://localhost:8000/api';

// ─── DOM refs ────────────────────────────────────────
const queryInput    = document.getElementById('query-input');
const llmToggle     = document.getElementById('llm-toggle');
const limitSelect   = document.getElementById('limit-select');
const searchBtn     = document.getElementById('search-btn');
const resultArea    = document.getElementById('result-area');
const resultChunks  = document.getElementById('result-chunks');
const resultCache   = document.getElementById('result-cache');
const resultContent = document.getElementById('result-content');
const errorArea     = document.getElementById('error-area');
const ingestBtn     = document.getElementById('ingest-btn');
const ingestLog     = document.getElementById('ingest-log');

const statusDot  = document.getElementById('status-dot');
const statusText = document.getElementById('header-status-text');
const statPdfs   = document.getElementById('stat-pdfs');
const statChunks = document.getElementById('stat-chunks');
const statVectors= document.getElementById('stat-vectors');
const statLangs  = document.getElementById('stat-langs');
const statLast   = document.getElementById('stat-last');
const statCacheEl= document.getElementById('stat-cache');


// ─── Status polling ──────────────────────────────────
async function fetchStatus() {
  try {
    const res = await fetch(`${API}/status`);
    if (!res.ok) throw new Error();
    const data = await res.json();

    statusDot.className    = 'status-dot online';
    statusText.textContent = 'sistema attivo';

    statPdfs.textContent    = data.total_pdfs;
    statChunks.textContent  = data.total_chunks;
    statVectors.textContent = data.total_vectors;
    statLangs.textContent   = (data.languages || []).join(', ') || '—';
    if (statCacheEl) statCacheEl.textContent = data.cached_queries ?? '—';

    if (data.last_ingested_at) {
      const d = new Date(data.last_ingested_at);
      statLast.textContent = d.toLocaleString('it-IT');
    } else {
      statLast.textContent = '—';
    }
  } catch {
    statusDot.className    = 'status-dot offline';
    statusText.textContent = 'sistema non raggiungibile';
  }
}

fetchStatus();
setInterval(fetchStatus, 15000);


// ─── Markdown-like renderer ───────────────────────────
function renderMarkdown(text) {
  const div = document.createElement('div');
  text.split('\n').forEach(line => {
    const p = document.createElement('div');
    if (line.startsWith('## ') || (line.startsWith('**') && line.endsWith('**'))) {
      p.className   = 'md-h2';
      p.textContent = line.replace(/^#+\s*/, '').replace(/\*\*/g, '');
    } else {
      let html = line
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/\*\*(.+?)\*\*/g, '<span class="md-bold">$1</span>')
        .replace(/`(.+?)`/g, '<span class="md-code">$1</span>');
      if (line.trimStart().startsWith('* ') || line.trimStart().startsWith('- ')) {
        html = '<span class="md-bullet">▸</span> ' + html.replace(/^[\s*\-]+/, '');
      }
      p.innerHTML = html;
    }
    div.appendChild(p);
  });
  return div;
}


// ─── Chunk renderer ───────────────────────────────────
function renderChunks(chunks) {
  const section = document.createElement('div');
  section.style.cssText = 'margin-top: 1.5rem; border-top: 1px solid var(--border); padding-top: 1rem;';

  const title = document.createElement('div');
  title.className   = 'md-h2';
  title.textContent = `CHUNK SELEZIONATI (${chunks.length})`;
  section.appendChild(title);

  chunks.forEach(chunk => {
    const card = document.createElement('div');
    card.style.cssText = `
      margin-top: 0.8rem;
      background: var(--bg3);
      border: 1px solid var(--border);
      border-left: 2px solid var(--amber);
      border-radius: 3px;
      padding: 0.8rem;
      font-size: 0.78rem;
    `;

    const meta = document.createElement('div');
    meta.style.cssText = 'color: var(--amber); margin-bottom: 0.4rem; font-size: 0.75rem;';
    const score   = chunk.combined_score != null ? chunk.combined_score.toFixed(3) : '—';
    const sources = chunk.sources ? chunk.sources.join(' + ') : '—';
    meta.textContent = `▸ ${chunk.filename}  |  pag. ${chunk.page_start ?? '?'}  |  score: ${score}  |  ${sources}`;

    const heading = document.createElement('div');
    heading.style.cssText = 'color: var(--text-dim); font-size: 0.7rem; margin-bottom: 0.5rem;';
    heading.textContent = (chunk.headings && chunk.headings.length) ? chunk.headings.join(' › ') : '';

    const text = document.createElement('div');
    text.style.cssText = 'color: var(--text); line-height: 1.7; white-space: pre-wrap; word-break: break-word;';
    text.textContent = chunk.text;

    card.appendChild(meta);
    if (chunk.headings && chunk.headings.length) card.appendChild(heading);
    card.appendChild(text);
    section.appendChild(card);
  });

  return section;
}


// ─── Query ────────────────────────────────────────────
async function runQuery() {
  const query = queryInput.value.trim();
  if (!query) return;

  setLoading(searchBtn, true);
  resultArea.hidden = true;
  errorArea.hidden  = true;

  try {
    const res = await fetch(`${API}/query`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        llm_synthesis: llmToggle.checked,
        limit: parseInt(limitSelect.value)
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `Errore ${res.status}`);
    }

    const data = await res.json();

    // Meta — mostra se il risultato viene dalla cache
    resultChunks.textContent = `${data.chunks_analyzed} chunk analizzati`;
    resultCache.textContent  = data.from_cache ? '⚡ dalla cache' : 'ricerca live';
    if (data.from_cache) {
      resultCache.style.color = 'var(--green)';
    } else {
      resultCache.style.color = '';
    }

    resultContent.innerHTML = '';

    if (data.synthesis) {
      resultContent.appendChild(renderMarkdown(data.synthesis));
    } else {
      const noSynth = document.createElement('div');
      noSynth.style.cssText = 'color: var(--text-dim); font-size: 0.85rem;';
      noSynth.textContent   = 'Sintesi LLM disattivata — attiva il toggle per ottenere la risposta elaborata.';
      resultContent.appendChild(noSynth);
    }

    if (data.chunks && data.chunks.length > 0) {
      resultContent.appendChild(renderChunks(data.chunks));
    }

    resultArea.hidden = false;
    fetchStatus(); // aggiorna contatore cache

  } catch (err) {
    errorArea.textContent = `ERRORE: ${err.message}`;
    errorArea.hidden = false;
  } finally {
    setLoading(searchBtn, false);
  }
}

queryInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); runQuery(); }
});
searchBtn.addEventListener('click', runQuery);


// ─── Ingestion ────────────────────────────────────────
async function runIngestion() {
  setLoading(ingestBtn, true);
  ingestLog.hidden    = false;
  ingestLog.innerHTML = '';
  addLog('Avvio ingestion di tutti i PDF locali...', 'info');

  try {
    const res = await fetch(`${API}/ingest/all`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force: false })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `Errore ${res.status}`);
    }

    const results = await res.json();
    results.forEach(r => {
      if (r.status === 'success')       addLog(`✓  ${r.filename} — ${r.chunks} chunk`, 'success');
      else if (r.status === 'skipped')  addLog(`→  ${r.filename} — già presente`, 'skip');
      else                              addLog(`✗  ${r.filename} — ${r.reason}`, 'error');
    });

    const success = results.filter(r => r.status === 'success').length;
    const skipped = results.filter(r => r.status === 'skipped').length;
    const errors  = results.filter(r => r.status === 'error').length;
    addLog(`─── Completato: ${success} nuovi, ${skipped} saltati, ${errors} errori`, 'info');
    addLog('Cache invalidata automaticamente.', 'info');

    fetchStatus();

  } catch (err) {
    addLog(`ERRORE: ${err.message}`, 'error');
  } finally {
    setLoading(ingestBtn, false);
  }
}

ingestBtn.addEventListener('click', runIngestion);


// ─── Helpers ──────────────────────────────────────────
function setLoading(btn, loading) {
  btn.querySelector('.btn-text').hidden  = loading;
  btn.querySelector('.btn-loader').hidden = !loading;
  btn.disabled = loading;
}

function addLog(msg, type = 'info') {
  const line = document.createElement('div');
  line.className   = `log-line log-${type}`;
  line.textContent = msg;
  ingestLog.appendChild(line);
  ingestLog.scrollTop = ingestLog.scrollHeight;
}
