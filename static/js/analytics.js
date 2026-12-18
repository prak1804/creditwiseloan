(async function () {
  const { api, fmt, esc, ui, COLORS, LABELS } = CW;
  let s, m;
  try { [s, m] = await Promise.all([api('dashboard/summary/'), api('model/metrics/')]); }
  catch (e) { ui.error(document.getElementById('an-error'), e); return; }
  const grid = { color: '#eef1f6' };
  const pctAxis = { min: 0, max: 1, ticks: { callback: v => Math.round(v * 100) + '%' }, grid };

  // ---------- applications ----------
  const t = s.totals;
  function rateChart(id, rows) {
    const el = document.getElementById(id);
    if (!rows.some(r => r.predicted)) { ui.empty(el.parentElement, 'bar-chart', 'No scored applications yet', 'Run the model on applications to populate this chart.'); return; }
    new Chart(el, { type: 'bar', data: { labels: rows.map(r => `${r.group} (n=${r.predicted})`), datasets: [{ label: 'Model approval rate', data: rows.map(r => r.model_approve_rate), backgroundColor: COLORS.primary, borderRadius: 6, maxBarThickness: 48 }] },
      options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => fmt.pct(c.raw) } } }, scales: { y: pctAxis, x: { grid: { display: false } } } } });
  }
  rateChart('c-credit', s.by_credit_band); rateChart('c-area', s.by_property_area); rateChart('c-emp', s.by_employment_status);
  const agreeEl = document.getElementById('c-agree');
  if (!t.reviews_recorded) ui.empty(agreeEl.parentElement, 'person-check', 'No decisions yet', 'Officer decisions will be compared with model recommendations here.');
  if (t.reviews_recorded) {
    const ok = t.human_model_agreement_rate;
    new Chart(agreeEl, { type: 'doughnut', data: { labels: ['Officer agreed with model', 'Officer differed from model'], datasets: [{ data: [Math.round(ok * 1000) / 10, Math.round((1 - ok) * 1000) / 10], backgroundColor: [COLORS.primary, COLORS.pending], borderColor: '#fff', borderWidth: 2 }] },
      options: { cutout: '65%', plugins: { legend: { position: 'right' }, tooltip: { callbacks: { label: c => c.label + ': ' + c.raw + '%' } } } } });
  }
  const daysEl = document.getElementById('c-days');
  if (!s.submissions_by_day.length) ui.empty(daysEl.parentElement, 'calendar', 'No submissions in the last 30 days', '');
  else new Chart(daysEl, { type: 'bar', data: { labels: s.submissions_by_day.map(d => fmt.day(d.date)), datasets: [{ label: 'Applications', data: s.submissions_by_day.map(d => d.count), backgroundColor: COLORS.primary, borderRadius: 4, maxBarThickness: 36 }] },
    options: { plugins: { legend: { display: false } }, scales: { y: { ticks: { precision: 0 }, grid }, x: { grid: { display: false } } } } });

  // ---------- model ----------
  document.getElementById('target-def').innerHTML = `<strong>Target:</strong> ${esc(m.target_definition)} Trained on ${fmt.num(m.dataset.labelled_rows)} labelled rows (${m.dataset.unlabelled_rows_excluded} unlabelled rows excluded); ${esc(m.split.strategy)}.`;
  const te = m.metrics.test;
  const k = (l, v, f) => `<div class="col-6 col-lg-2"><div class="cw-card cw-kpi"><div><div class="cw-kpi-label">${l}</div><div class="cw-kpi-value tabular">${v}</div><div class="cw-kpi-foot">${f}</div></div></div></div>`;
  document.getElementById('metric-kpis').innerHTML = [
    k('Model', `<span style="font-size:1.15rem">${esc(m.model.name)}</span>`, 'v' + esc(m.model.version)), k('ROC-AUC', te.roc_auc.toFixed(3), 'test set'), k('PR-AUC', te.pr_auc.toFixed(3), 'test set'),
    k('F1', te.f1.toFixed(3), 'at threshold ' + te.threshold), k('Precision / recall', `${te.precision.toFixed(2)} / ${te.recall.toFixed(2)}`, 'test set'),
    k('Accuracy', fmt.pct(te.accuracy), `baseline ${fmt.pct(m.metrics.test_majority_class_baseline_accuracy)}`)].join('');
  document.getElementById('comparison').innerHTML = `<table class="table cw-table mb-0"><thead><tr><th>Model</th><th class="text-end">CV ROC-AUC</th><th class="text-end">ROC-AUC</th><th class="text-end">PR-AUC</th><th class="text-end">F1 @best t</th><th class="text-end">Brier</th></tr></thead><tbody>
    ${Object.entries(m.model_comparison).map(([n, r]) => `<tr style="cursor:default" class="${n === m.model.name ? 'table-primary' : ''}"><td class="fw-medium">${esc(n)}${n === m.model.name ? ' <span class="badge text-bg-primary ms-1">selected</span>' : ''}</td>
      <td class="text-end tabular">${r.cv_roc_auc_mean.toFixed(3)} <span class="text-muted small">±${r.cv_roc_auc_std.toFixed(3)}</span></td><td class="text-end tabular">${r['validation_at_0.5'].roc_auc.toFixed(3)}</td>
      <td class="text-end tabular">${r['validation_at_0.5'].pr_auc.toFixed(3)}</td><td class="text-end tabular">${r.validation_at_best_f1_threshold.f1.toFixed(3)} <span class="text-muted small">t=${r.validation_at_best_f1_threshold.threshold}</span></td><td class="text-end tabular">${r['validation_at_0.5'].brier.toFixed(3)}</td></tr>`).join('')}
    </tbody></table><div class="px-3 py-2 small text-muted">${esc(m.training_config.selection_rule)}. Hyper-parameters: ${esc(JSON.stringify(m.training_config.best_params))}.</div>`;
  const cm = te.confusion_matrix;
  document.getElementById('cm-sub').textContent = `${te.n} held-out applications · threshold ${te.threshold}`;
  const cell = (v, l, tone) => `<div class="p-3 rounded-3 text-center tone-${tone}"><div class="fs-3 fw-bold tabular">${v}</div><div class="small">${l}</div></div>`;
  document.getElementById('cm').innerHTML = `<div class="row g-2 mb-2 small text-muted text-center"><div class="col-6">Predicted reject</div><div class="col-6">Predicted approve</div></div>
    <div class="row g-2"><div class="col-6">${cell(cm.tn, 'True reject', 'approve')}</div><div class="col-6">${cell(cm.fp, 'False approve', 'reject')}</div>
    <div class="col-6">${cell(cm.fn, 'False reject', 'reject')}</div><div class="col-6">${cell(cm.tp, 'True approve', 'approve')}</div></div>
    <p class="small text-muted mt-3 mb-0">Rows: actual historical decision (top: rejected, bottom: approved).</p>`;
  const tt = m.threshold_table;
  new Chart(document.getElementById('c-threshold'), { type: 'line', data: { labels: tt.map(r => r.threshold.toFixed(2)), datasets: [
    { label: 'Precision', data: tt.map(r => r.precision), borderColor: COLORS.primary, backgroundColor: COLORS.primary, tension: .3 },
    { label: 'Recall', data: tt.map(r => r.recall), borderColor: COLORS.approve, backgroundColor: COLORS.approve, tension: .3 },
    { label: 'F1', data: tt.map(r => r.f1), borderColor: COLORS.violet, backgroundColor: COLORS.violet, tension: .3, borderDash: [5, 4] }] },
    options: { scales: { y: { min: 0, max: 1, grid }, x: { title: { display: true, text: `decision threshold (chosen: ${m.training_config.decision_threshold})` }, grid: { display: false } } }, plugins: { legend: { position: 'bottom' } } } });
  const c = m.calibration;
  document.getElementById('calib').innerHTML = `<table class="table table-sm small"><thead><tr><th></th><th class="text-end">Brier</th><th class="text-end">ECE</th></tr></thead><tbody>
    <tr><td>Validation (raw)</td><td class="text-end">${c.validation_raw.brier}</td><td class="text-end">${c.validation_raw.ece}</td></tr>
    <tr><td>Test (raw)</td><td class="text-end">${c.test_raw.brier}</td><td class="text-end">${c.test_raw.ece}</td></tr>
    <tr><td>Test (Platt-scaled)</td><td class="text-end">${c.test_platt.brier}</td><td class="text-end">${c.test_platt.ece}</td></tr></tbody></table>
    <p class="small mb-2"><strong>Decision:</strong> ${esc(c.decision)}.</p>
    <p class="small text-muted mb-0">The deployed score ${m.training_config.calibrated ? 'is Platt-scaled, with' : 'is the raw model output, with'} a test-set expected calibration error of ${(m.training_config.calibrated ? c.test_platt.ece : c.test_raw.ece).toFixed(3)}. With only ${te.n} test rows this estimate is noisy, so the app shows the number as a <em>model score</em>, not a guaranteed probability.</p>`;

  // ---------- explainability ----------
  const imp = m.global_importance;
  document.getElementById('ex-disclaimer').textContent = m.explainability_disclaimer || '';
  if (!imp.length) ui.empty(document.getElementById('c-imp').parentElement, 'bar-chart', 'Not available', 'Explainability artefact missing.');
  else new Chart(document.getElementById('c-imp'), { type: 'bar', data: { labels: imp.map(r => LABELS[r.feature] || r.feature), datasets: [{ label: 'ROC-AUC drop', data: imp.map(r => r.importance), backgroundColor: imp.map((r, i) => i < 2 ? COLORS.primary : '#8fb0ee'), borderRadius: 5 }] },
    options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { grid, title: { display: true, text: 'drop in ROC-AUC when the input is shuffled' } }, y: { grid: { display: false } } } } });

  // ---------- fairness ----------
  const fa = m.fairness, attrs = Object.keys(fa.by_group || {});
  document.getElementById('fair-method').textContent = fa.method || '';
  const sel = document.getElementById('fair-attr');
  sel.innerHTML = attrs.map(a => `<option value="${a}">${a.replace(/_/g, ' ')}</option>`).join('');
  let fairChart;
  function drawFair(a) {
    const g = fa.by_group[a].groups, names = Object.keys(g).filter(n => n !== 'Missing');
    if (fairChart) fairChart.destroy();
    fairChart = new Chart(document.getElementById('c-fair'), { type: 'bar', data: { labels: names.map(n => `${n} (n=${g[n].n})`), datasets: [
      { label: 'Historical approval rate', data: names.map(n => g[n].actual_approval_rate), backgroundColor: COLORS.muted, borderRadius: 5 },
      { label: 'Model approval rate', data: names.map(n => g[n].predicted_approval_rate), backgroundColor: COLORS.primary, borderRadius: 5 }] },
      options: { scales: { y: { ...pctAxis, max: .7 }, x: { grid: { display: false } } }, plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: c => c.dataset.label + ': ' + fmt.pct(c.raw) } } } } });
    document.getElementById('fair-table').innerHTML = `<table class="table table-sm small mb-0"><thead><tr><th>Group</th><th class="text-end">n</th><th class="text-end">Hist. rate</th><th class="text-end">Model rate</th><th class="text-end">TPR</th><th class="text-end">FPR</th><th class="text-end">Precision</th></tr></thead><tbody>
      ${Object.entries(g).map(([n, r]) => `<tr><td>${esc(n)}${r.sufficient_sample ? '' : ' <span class="badge text-bg-warning">small n</span>'}</td><td class="text-end">${r.n}</td><td class="text-end">${fmt.pct(r.actual_approval_rate)}</td><td class="text-end">${fmt.pct(r.predicted_approval_rate)}</td><td class="text-end">${r.tpr ?? '—'}</td><td class="text-end">${r.fpr ?? '—'}</td><td class="text-end">${r.precision ?? '—'}</td></tr>`).join('')}</tbody></table>`;
  }
  sel.onchange = () => drawFair(sel.value);
  if (attrs.length) drawFair(attrs[0]);
  document.getElementById('fair-summary').innerHTML = `<table class="table table-sm small mb-0"><thead><tr><th>Attribute</th><th class="text-end" title="Max minus min model approval rate">Parity gap</th><th class="text-end" title="Min/max model approval rate">DI ratio</th><th class="text-end" title="Max minus min true-positive rate">TPR gap</th></tr></thead><tbody>
    ${attrs.map(a => { const x = fa.by_group[a].summary; return `<tr><td>${a.replace(/_/g, ' ')}</td><td class="text-end">${x.demographic_parity_difference}</td><td class="text-end ${x.disparate_impact_ratio < .8 ? 'text-danger fw-semibold' : ''}">${x.disparate_impact_ratio}</td><td class="text-end">${x.equal_opportunity_difference}</td></tr>`; }).join('')}</tbody></table>
    <div class="px-3 py-2 small text-muted">DI ratio below 0.8 (the "four-fifths" rule of thumb) is highlighted for closer review.</div>`;
  const ab = fa.ablation_with_sensitive_features || {}, px = fa.proxy_check || {};
  document.getElementById('fair-extra').innerHTML = `<h3 class="h6 fw-semibold">Sensitive-feature checks</h3>
    <p class="small mb-2">If Gender and Marital status were added as inputs, the Gender parity gap would be <strong>${ab.Gender ? ab.Gender.demographic_parity_difference : '—'}</strong> (vs ${fa.by_group.Gender.summary.demographic_parity_difference} without them). Excluding them changes little, because group gaps are already in the historical labels.</p>
    <p class="small mb-0">Proxy test: model inputs predict Gender with ROC-AUC <strong>${px.cv_roc_auc ?? '—'}</strong>. ${esc(px.interpretation || '')}</p>`;
  const live = [['Gender', s.by_gender], ['Marital status', s.by_marital_status]];
  document.getElementById('fair-live').innerHTML = `<table class="table table-sm small mb-0"><thead><tr><th>Attribute</th><th>Group</th><th class="text-end">Scored</th><th class="text-end">Model approve rate</th></tr></thead><tbody>
    ${live.flatMap(([a, rows]) => rows.map(r => `<tr><td>${a}</td><td>${esc(r.group)}</td><td class="text-end">${r.predicted}${r.predicted < 30 ? ' <span class="badge text-bg-warning">small n</span>' : ''}</td><td class="text-end">${fmt.pct(r.model_approve_rate)}</td></tr>`)).join('') || '<tr><td colspan="4" class="text-muted">No scored applications yet.</td></tr>'}</tbody></table>`;
  // Charts created inside hidden tabs have zero size; resize them when their tab is shown.
  document.querySelectorAll('button[data-bs-toggle="pill"]').forEach(b => b.addEventListener('shown.bs.tab', () => {
    Object.values(Chart.instances).forEach(ch => ch.resize());
  }));
})();
