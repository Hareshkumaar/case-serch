const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

let samples = [];
let lastReport = null;
let progressTimer = null;

function showScreen(name) {
  const valid = ['home', 'case', 'report'].includes(name) ? name : 'home';
  if (valid === 'report' && !lastReport) {
    location.hash = '#home';
    return;
  }
  $('screen-home').hidden = valid !== 'home';
  $('screen-case').hidden = valid !== 'case';
  $('screen-report').hidden = valid !== 'report';
  window.scrollTo(0, 0);
}

function handleRoute() {
  const h = (location.hash || '#home').slice(1);
  showScreen(h);
}

function fillFormFromSample(sample) {
  $('case-type').value = sample.case_type || '';
  $('case-summary').value = sample.summary || '';
  $('case-date').value = sample.incident_date || '';
  const wanted = new Set(sample.evidence || []);
  document.querySelectorAll('input[name="evidence"]').forEach(cb => {
    cb.checked = wanted.has(cb.value);
  });
  $('form-error').hidden = true;
}

function startLoadingProgress() {
  $('case-form').hidden = true;
  $('loading-view').hidden = false;
  const items = Array.from($('progress-steps').querySelectorAll('li'));
  let idx = 0;
  const render = () => {
    items.forEach((li, i) => {
      li.className = i < idx ? 'done' : i === idx ? 'active' : '';
    });
  };
  render();
  progressTimer = setInterval(() => {
    if (idx < items.length - 1) {
      idx += 1;
      render();
    }
  }, 2600);
}

function stopLoadingProgress() {
  clearInterval(progressTimer);
  $('loading-view').hidden = true;
  $('case-form').hidden = false;
}

function renderReport(r) {
  lastReport = r;
  const score = Number(r.score || 0);
  const cls = r.label === 'Strong' ? 'strong' : r.label === 'Medium' ? 'medium' : 'weak';
  const strokeColor = r.label === 'Strong' ? '#15803d' : r.label === 'Medium' ? '#b45309' : '#b91c1c';

  $('rep-score').textContent = score;
  $('ring-val').style.stroke = strokeColor;
  $('ring-val').style.strokeDashoffset = (251.3 * (1 - score / 100)).toFixed(1);

  const lbl = $('rep-label');
  lbl.textContent = r.label;
  lbl.className = `rep-label ${cls}`;
  $('rep-suggestion').textContent = `Suggestion: ${r.suggestion}`;
  const metaParts = [];
  if (r.detected_category) metaParts.push(`Category: ${r.detected_category}`);
  if (r.client_role) metaParts.push(`Role: ${r.client_role}`);
  if (r.intake_clarity) metaParts.push(`Clarity: ${r.intake_clarity}/5`);
  $('rep-meta').textContent = metaParts.join(' · ');
  $('rep-meta').hidden = metaParts.length === 0;
  $('rep-summary').textContent = r.summary || '';

  const intakeParts = r.structured_parts || [];
  $('rep-intake-sec').hidden = intakeParts.length === 0;
  $('rep-intake').innerHTML = intakeParts.map(p => `<li>${esc(p)}</li>`).join('');

  const gevalParts = r.geval_parts || [];
  $('rep-geval-sec').hidden = gevalParts.length === 0;
  $('rep-geval').innerHTML = gevalParts.map(p =>
    `<li><strong>${esc(p.title)} — ${esc(p.score)}/5 (${esc(p.level)})</strong><span>${esc(p.reason)}</span></li>`
  ).join('');

  $('rep-laws').innerHTML = (r.laws || []).map(l =>
    `<li><strong>${esc(l.act)} — ${esc(l.section)}</strong><span>${esc(l.note)}</span></li>`
  ).join('') || '<li><span>No direct law library match found. Verify applicable statutes manually.</span></li>';

  const lim = r.limitation || {};
  $('rep-limitation').textContent = lim.note || 'Limitation period not determined.';

  $('rep-strong').innerHTML = (r.strong_points || []).map(p => `<li>${esc(p)}</li>`).join('');

  const risksAndGaps = [
    ...(r.risks || []),
    ...(r.missing_evidence || []).map(m => `Missing evidence: ${m}`),
  ];
  $('rep-risks').innerHTML = risksAndGaps.map(x => `<li>${esc(x)}</li>`).join('');

  const cases = r.similar_cases || [];
  $('rep-cases-count').textContent = cases.length;
  $('rep-cases').innerHTML = cases.map(c => {
    const resCls = c.result === 'in_favour' ? 'badge-strong' : c.result === 'against' ? 'badge-weak' : 'badge-medium';
    const resText = c.result === 'in_favour' ? 'In favour' : c.result === 'against' ? 'Against' : 'Unclear';
    return `
      <div class="case-row">
        <div class="case-row-top">
          <strong>${esc(c.title)}</strong>
          <span class="${resCls}"><strong>${resText}</strong></span>
        </div>
        <div class="case-meta">${esc(c.court)}${c.year ? ' · ' + esc(c.year) : ''}</div>
        <p class="case-summary">${esc(c.summary)}</p>
        <a class="case-link" href="${esc(c.url)}" target="_blank" rel="noopener">Open source judgment ↗</a>
      </div>`;
  }).join('') || '<p class="hint">No verified judgment links were returned for this query.</p>';

  $('rep-disclaimer').textContent = r.disclaimer || 'Decision support only. Not legal advice.';
  $('rep-footnote').textContent = `Model used: ${r.model_used || 'gemini'}${r.cached ? ' · Loaded from SQLite cache' : ''}`;
}

async function runAnalysis(payload) {
  $('form-error').hidden = true;
  $('btn-analyze').disabled = true;
  $('btn-sample').disabled = true;
  startLoadingProgress();
  try {
    const report = await analyzeCase(payload);
    stopLoadingProgress();
    renderReport(report);
    location.hash = '#report';
  } catch (err) {
    stopLoadingProgress();
    $('form-error').textContent = err.message || 'Unable to analyze case right now.';
    $('form-error').hidden = false;
  } finally {
    $('btn-analyze').disabled = false;
    $('btn-sample').disabled = false;
  }
}

async function init() {
  window.addEventListener('hashchange', handleRoute);

  samples = await fetchSamples().catch(() => []);
  $('sample-links').innerHTML = samples.map((s, idx) =>
    `<button type="button" class="sample-btn" data-s="${idx}">Sample ${idx + 1}: ${esc(s.id.replace('demo_', ''))}</button>`
  ).join('');
  $('sample-links').querySelectorAll('button').forEach(btn => {
    btn.onclick = () => fillFormFromSample(samples[Number(btn.dataset.s)]);
  });

  $('btn-sample').onclick = async () => {
    if (!samples.length) samples = await fetchSamples().catch(() => []);
    if (!samples.length) return;
    fillFormFromSample(samples[0]);
    location.hash = '#case';
    await runAnalysis(samples[0]);
  };

  $('case-file').onchange = async e => {
    const file = e.target.files?.[0];
    if (!file) return;
    $('upload-hint').hidden = true;
    if (file.size > MAX_UPLOAD_BYTES) {
      e.target.value = '';
      $('upload-label').textContent = 'Choose file (.pdf or .txt, max 10 MB)';
      $('upload-hint').textContent = 'File too large (max 10 MB).';
      $('upload-hint').hidden = false;
      return;
    }
    $('upload-label').textContent = `Reading ${file.name}...`;
    try {
      const res = await uploadCaseFile(file);
      $('upload-label').textContent = `Loaded: ${res.filename}`;
      if (res.ocr_needed) {
        $('upload-hint').textContent = 'This PDF appears to be scanned (no selectable text found). Paste case text manually or use a text-based PDF.';
        $('upload-hint').hidden = false;
      } else {
        $('case-summary').value = res.text || '';
        $('upload-hint').textContent = 'Extracted text placed above. You can edit it before analyzing.';
        $('upload-hint').hidden = false;
      }
    } catch (err) {
      $('upload-label').textContent = 'Choose file (.pdf or .txt, max 10 MB)';
      $('upload-hint').textContent = err.message;
      $('upload-hint').hidden = false;
    }
  };

  $('case-form').onsubmit = async e => {
    e.preventDefault();
    const case_type = $('case-type').value.trim();
    const summary = $('case-summary').value.trim();
    const incident_date = $('case-date').value;
    const evidence = Array.from(document.querySelectorAll('input[name="evidence"]:checked')).map(c => c.value);

    if (case_type.length < 2 || summary.length < 10) {
      $('form-error').textContent = 'Please enter a case category or 2–4 keywords, plus a short description of what happened.';
      $('form-error').hidden = false;
      return;
    }
    await runAnalysis({ case_type, summary, incident_date, evidence });
  };

  handleRoute();
}

init();
