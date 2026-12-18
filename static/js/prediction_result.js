(async function () {
  const { api, fmt, esc, ui } = CW;
  const root = document.getElementById('result-root'), id = root.dataset.id;
  let app, pred;
  try { [app, pred] = await Promise.all([api(`applications/${id}/`), api(`applications/${id}/prediction/`)]); }
  catch (e) {
    if (e.status === 404) { ui.empty(root, 'cpu', 'No recommendation yet', 'Run the model on this application first.', `<a class="btn btn-primary btn-sm" href="/applications/${id}/">Open application</a>`); return; }
    ui.error(root, e); return;
  }
  const approve = pred.recommendation === 'APPROVE';
  const reviewed = app.status === 'APPROVED' || app.status === 'REJECTED';
  root.innerHTML = `
  <div class="row g-3">
    <div class="col-lg-5">
      <div class="cw-result ${pred.recommendation} mb-3">
        <div class="eyebrow mb-2"><i class="bi bi-cpu me-1"></i>Model recommendation · not a final decision</div>
        <div class="d-flex align-items-end justify-content-between gap-3">
          <div><div class="verdict">${approve ? 'Recommend approval' : 'Recommend rejection'}</div><div class="opacity-75 small mt-1">${esc(app.applicant_name)} · ${esc(app.reference)}</div></div>
          <div class="text-end"><div class="score tabular">${fmt.score(pred.score)}</div><div class="small opacity-75">model score</div></div>
        </div>
      </div>
      <div class="cw-card mb-3"><div class="cw-card-body">
        <div class="d-flex justify-content-between small mb-2"><span class="fw-semibold">Score vs decision threshold</span><span class="text-muted">threshold ${pred.threshold.toFixed(2)}</span></div>
        <div class="cw-gauge my-3"><div class="cw-gauge-threshold" style="left:${pred.threshold * 100}%"></div><div class="cw-gauge-marker" style="left:${pred.score * 100}%"></div></div>
        <div class="d-flex justify-content-between small text-muted"><span>0 · reject</span><span>1 · approve</span></div>
        <p class="small text-muted mt-3 mb-0">The score is the model's estimate of how likely an application like this was to be approved under historical decisions. Calibration was evaluated on held-out data (see Analytics); treat it as an approximate score, not a guaranteed probability, and not a measure of repayment risk.</p>
      </div></div>
      <div class="cw-card mb-3"><div class="cw-card-body">
        <dl class="cw-kv" style="grid-template-columns:1fr 1fr">
          <div><dt>Model</dt><dd>${esc(pred.model_name)}</dd></div><div><dt>Version</dt><dd>v${esc(pred.model_version)}</dd></div>
          <div><dt>Generated</dt><dd>${fmt.date(pred.created_at)}</dd></div><div><dt>Run by</dt><dd>${esc(pred.created_by)}</dd></div>
          <div><dt>Loan amount</dt><dd>${fmt.money(app.loan_amount)}</dd></div><div><dt>Status</dt><dd>${ui.pill(app.status)}</dd></div>
        </dl>
      </div></div>
      <div class="d-grid gap-2">
        ${reviewed ? `<a class="btn btn-light border" href="/applications/${id}/#reviews"><i class="bi bi-clipboard-check me-1"></i>View final decision</a>`
                   : `<a class="btn btn-primary" href="/applications/${id}/#review"><i class="bi bi-person-check me-1"></i>Proceed to human review</a>`}
        <a class="btn btn-light border" href="/applications/${id}/"><i class="bi bi-file-text me-1"></i>Full application &amp; history</a>
      </div>
    </div>
    <div class="col-lg-7">
      <div class="cw-card h-100"><div class="cw-card-header"><div><h2>Why the model scored it this way</h2><div class="sub">Feature contributions (SHAP) for this application</div></div></div>
        <div class="cw-card-body" id="explain"></div></div>
    </div>
  </div>`;
  CWExplain(document.getElementById('explain'), pred, { top: 12 });
})();
