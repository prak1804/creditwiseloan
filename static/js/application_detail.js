(async function () {
  const { api, fmt, esc, ui } = CW;
  const root = document.getElementById('detail-root'), id = root.dataset.id, role = root.dataset.role;
  const predictErr = new URLSearchParams(location.search).get('predict_error');

  async function render() {
    let app, preds, reviews, audit, notes;
    try {
      [app, preds, reviews, audit, notes] = await Promise.all([api(`applications/${id}/`), api(`applications/${id}/predictions/`), api(`applications/${id}/reviews/`), api(`applications/${id}/audit/`), api(`applications/${id}/notifications/`)]);
    } catch (e) { ui.error(root, e); return; }
    const pred = preds[0];
    const decided = app.status === 'APPROVED' || app.status === 'REJECTED';
    const canReview = pred && (!decided || role === 'ADMIN');
    const kv = (l, v) => `<div><dt>${l}</dt><dd>${v}</dd></div>`;
    root.innerHTML = `
    ${predictErr ? `<div class="cw-error mb-3"><i class="bi bi-exclamation-triangle me-2"></i>The application was saved, but the model could not run: ${esc(predictErr)}</div>` : ''}
    <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
      <span class="cw-ref fs-6">${esc(app.reference)}</span>${ui.pill(app.status)}
      ${app.source === 'CSV_IMPORT' ? `<span class="badge text-bg-light border">Imported from dataset · Applicant_ID ${app.source_applicant_id}</span>` : ''}
      ${app.source === 'SELF_SERVICE' ? '<span class="badge text-bg-light border"><i class="bi bi-globe2 me-1"></i>Applied online</span>' : ''}
      <span class="text-muted small ms-2">Submitted ${fmt.date(app.submitted_at)} by ${esc(app.created_by)}</span>
      <div class="ms-auto d-flex gap-2">
        ${app.letter_url ? `<a class="btn btn-light border" href="${esc(app.letter_url)}" target="_blank" rel="noopener" id="letter-btn"><i class="bi bi-file-earmark-pdf me-1"></i>Decision letter</a>` : ''}
        ${pred ? `<a class="btn btn-light border" href="/applications/${id}/result/"><i class="bi bi-cpu me-1"></i>Recommendation</a>` : ''}
        <button class="btn ${pred ? 'btn-light border' : 'btn-primary'}" id="run-model"><i class="bi bi-lightning-charge me-1"></i>${pred ? 'Re-run model' : 'Run model'}</button>
      </div>
    </div>
    <div class="row g-3">
      <div class="col-xl-7">
        <div class="cw-card mb-3"><div class="cw-card-header"><h2>Applicant &amp; loan</h2></div><div class="cw-card-body">
          <dl class="cw-kv">
            ${kv('Loan amount', fmt.money(app.loan_amount))}${kv('Term', app.loan_term + ' months')}${kv('Purpose', esc(app.loan_purpose))}
            ${kv('Applicant income', fmt.money(app.applicant_income) + '/mo')}${kv('Co-applicant income', fmt.money(app.coapplicant_income) + '/mo')}${kv('Combined income', fmt.money(app.total_income) + '/mo')}
            ${kv('Credit score', app.credit_score)}${kv('Debt-to-income', Number(app.dti_ratio).toFixed(2))}${kv('Existing loans', app.existing_loans)}
            ${kv('Savings', fmt.money(app.savings))}${kv('Collateral', fmt.money(app.collateral_value))}${kv('Employment', esc(app.employment_status) + ' · ' + esc(app.employer_category))}
            ${kv('Age', app.age)}${kv('Dependents', app.dependents)}${kv('Education', esc(app.education_level))}
            ${kv('Property area', esc(app.property_area))}${kv('Gender <i class="bi bi-shield-lock" title="Not used by the model"></i>', esc(app.gender))}${kv('Marital status <i class="bi bi-shield-lock" title="Not used by the model"></i>', esc(app.marital_status))}
          </dl>
          ${app.employment_status === 'Unemployed' && app.employer_category !== 'Unemployed' ? '<div class="cw-notice warn mt-3"><i class="bi bi-exclamation-circle"></i><div>Employment status is "Unemployed" but an employer category is given. Please verify employment details.</div></div>' : ''}
        </div></div>
        <div class="cw-card mb-3"><div class="cw-card-header"><div><h2>Model explanation</h2><div class="sub">${pred ? 'Latest run · v' + esc(pred.model_version) : 'Not yet scored'}</div></div></div>
          <div class="cw-card-body" id="explain"></div></div>
        <div class="cw-card"><div class="cw-card-header"><div><h2>Prediction history</h2><div class="sub">Every model run is kept</div></div></div>
          <div class="table-responsive" id="pred-history"></div></div>
      </div>
      <div class="col-xl-5">
        ${pred ? `<div class="cw-result ${pred.recommendation} mb-3"><div class="eyebrow mb-1">Model recommendation · decision support</div>
          <div class="d-flex justify-content-between align-items-end"><div class="verdict" style="font-size:1.5rem">${pred.recommendation === 'APPROVE' ? 'Recommend approval' : 'Recommend rejection'}</div>
          <div class="text-end"><div class="score tabular" style="font-size:2rem">${fmt.score(pred.score)}</div><div class="small opacity-75">score · threshold ${pred.threshold.toFixed(2)}</div></div></div></div>` : ''}
        <div class="cw-card mb-3" id="review"><div class="cw-card-header"><div><h2>Human review</h2><div class="sub">Final decision by a loan officer</div></div></div>
          <div class="cw-card-body" id="review-body"></div></div>
        <div class="cw-card mb-3" id="reviews"><div class="cw-card-header"><h2>Previous reviews</h2></div><div class="cw-card-body" id="review-history"></div></div>
        <div class="cw-card mb-3" id="comms"><div class="cw-card-header"><div><h2>Applicant emails</h2><div class="sub">${app.applicant_email ? esc(app.applicant_email) : 'No email address on file'}</div></div></div><div class="cw-card-body" id="notifications"></div></div>
        <div class="cw-card"><div class="cw-card-header"><div><h2>Audit trail</h2><div class="sub">Append-only record of actions</div></div></div><div class="cw-card-body" id="audit"></div></div>
      </div>
    </div>`;

    // explanation
    const ex = document.getElementById('explain');
    if (pred) CWExplain(ex, pred, { top: 8 }); else ui.empty(ex, 'cpu', 'No model recommendation yet', 'Run the model to see a recommendation and its explanation.');
    // prediction history
    const ph = document.getElementById('pred-history');
    if (!preds.length) ui.empty(ph, 'clock-history', 'No runs yet', 'Model runs will be listed here.');
    else ph.innerHTML = `<table class="table cw-table mb-0"><thead><tr><th>When</th><th>Result</th><th>Score</th><th>Model</th><th>By</th></tr></thead><tbody>
      ${preds.map(p => `<tr style="cursor:default"><td class="small">${fmt.date(p.created_at)}</td><td>${ui.pill(p.recommendation)}</td><td>${ui.scoreBar(p.score, p.threshold)}</td><td class="small">${esc(p.model_name)} v${esc(p.model_version)}</td><td class="small">${esc(p.created_by)}</td></tr>`).join('')}</tbody></table>`;
    // review form
    const rb = document.getElementById('review-body');
    if (!pred) rb.innerHTML = '<div class="cw-notice"><i class="bi bi-info-circle"></i><div>Run the model first. A review records the officer\'s decision alongside the recommendation they saw.</div></div>';
    else if (!canReview) rb.innerHTML = `<div class="cw-notice"><i class="bi bi-lock"></i><div>A final decision (<strong>${esc(app.status_display)}</strong>) has been recorded. Only an Admin can override it.</div></div>`;
    else {
      rb.innerHTML = `${decided ? '<div class="cw-notice warn mb-3"><i class="bi bi-exclamation-triangle"></i><div>This application already has a final decision. Saving will record an <strong>admin override</strong>.</div></div>' : ''}
        <form id="review-form" novalidate>
          <label class="form-label">Final decision <span class="text-danger">*</span></label>
          <div class="d-flex gap-2 mb-3" role="radiogroup">
            <input type="radio" class="btn-check" name="decision" id="d-approve" value="APPROVED" required><label class="btn btn-outline-success flex-fill" for="d-approve"><i class="bi bi-check-circle me-1"></i>Approve loan</label>
            <input type="radio" class="btn-check" name="decision" id="d-reject" value="REJECTED"><label class="btn btn-outline-danger flex-fill" for="d-reject"><i class="bi bi-x-circle me-1"></i>Reject loan</label>
          </div>
          <div class="invalid-feedback d-block mb-2" id="decision-err" hidden>Choose a decision.</div>
          <label class="form-label" for="notes">Review notes <span class="text-danger">*</span></label>
          <textarea class="form-control mb-1" id="notes" name="notes" rows="4" minlength="10" maxlength="4000" required placeholder="Documents checked, reasoning, and why you agree or disagree with the model…"></textarea>
          <div class="invalid-feedback" id="notes-err">Please add notes of at least 10 characters.</div>
          <div class="form-text mb-3">The model's recommendation is advisory. Your decision and notes are stored with your name in the audit trail.</div>
          <div id="review-error"></div>
          <button class="btn btn-primary w-100" type="submit" id="review-btn"><i class="bi bi-clipboard-check me-1"></i>Record final decision</button>
        </form>`;
      const f = document.getElementById('review-form');
      f.addEventListener('change', e => { if (e.target.name === 'decision') document.getElementById('decision-err').hidden = true; });
      f.notes.addEventListener('input', () => { if (f.notes.value.trim().length >= 10) f.notes.classList.remove('is-invalid'); });
      f.addEventListener('submit', async e => {
        e.preventDefault();
        const decision = f.querySelector('input[name=decision]:checked'), notes = f.notes;
        document.getElementById('decision-err').hidden = !!decision;
        notes.classList.toggle('is-invalid', notes.value.trim().length < 10);
        if (!decision || notes.value.trim().length < 10) return;
        const btn = document.getElementById('review-btn'); ui.busy(btn, true, 'Saving decision…');
        try { await api(`applications/${id}/review/`, { method: 'POST', body: { decision: decision.value, notes: notes.value } }); await render(); document.getElementById('reviews').scrollIntoView({ behavior: 'smooth' }); }
        catch (err) { ui.busy(btn, false); ui.error(document.getElementById('review-error'), err); }
      });
    }
    // review history
    const rh = document.getElementById('review-history');
    if (!reviews.length) ui.empty(rh, 'chat-square-text', 'No reviews yet', 'Recorded decisions will appear here.');
    else rh.innerHTML = reviews.map(r => `<div class="border rounded-3 p-3 mb-2">
        <div class="d-flex align-items-center gap-2 mb-1">${ui.pill(r.decision)}${r.is_override ? '<span class="badge text-bg-warning">Override</span>' : ''}
        <span class="small ms-auto ${r.agrees_with_model ? 'text-success' : 'text-danger'}"><i class="bi bi-${r.agrees_with_model ? 'check2' : 'arrow-left-right'}"></i> ${r.agrees_with_model ? 'Agrees with model' : 'Differs from model'}</span></div>
        <div class="small mb-1" style="white-space:pre-wrap">${esc(r.notes)}</div>
        <div class="text-muted small">${esc(r.reviewer)} (${esc(r.reviewer_role)}) · ${fmt.date(r.created_at)}</div></div>`).join('');
    // applicant emails
    const nb = document.getElementById('notifications');
    const nStatus = { SENT: 'text-bg-success', LOGGED: 'text-bg-secondary', FAILED: 'text-bg-danger' };
    if (!notes.length) ui.empty(nb, 'envelope', 'No emails yet', app.applicant_email ? 'The applicant is emailed when the decision is recorded.' : 'Add an email address to notify the applicant.');
    else nb.innerHTML = notes.map(n => `<details class="border rounded-3 p-2 px-3 mb-2"><summary class="small d-flex align-items-center gap-2">
        <span class="fw-medium">${esc(n.kind_display)}</span><span class="badge ${nStatus[n.status] || 'text-bg-light'}" title="${esc(n.status_display)}">${esc(n.status === 'LOGGED' ? 'Logged' : n.status_display)}</span>
        <span class="text-muted ms-auto">${fmt.date(n.created_at)}</span></summary>
        <div class="small fw-medium mt-2">${esc(n.subject)}</div><pre class="small mb-0 mt-1" style="white-space:pre-wrap;font-family:inherit">${esc(n.body)}</pre>
        ${n.error ? `<div class="text-danger small mt-1">${esc(n.error)}</div>` : ''}</details>`).join('');
    // audit
    const au = document.getElementById('audit');
    au.innerHTML = `<ul class="cw-timeline">${audit.map(a => `<li class="${a.action}"><div class="fw-medium small">${esc(a.action_display)}</div>
      <div class="text-muted small">${esc(a.actor)} · ${fmt.date(a.created_at)}${a.details.recommendation ? ` · ${a.details.recommendation} (${Number(a.details.score).toFixed(2)}), v${esc(a.details.model_version)}` : ''}${a.details.decision ? ` · ${a.details.decision}` : ''}</div></li>`).join('')}</ul>`;
    // run model
    document.getElementById('run-model').onclick = async ev => {
      const b = ev.currentTarget; ui.busy(b, true, 'Running model…');
      try { await api(`applications/${id}/predict/`, { method: 'POST' }); location = `/applications/${id}/result/`; }
      catch (err) { ui.busy(b, false); const box = document.createElement('div'); root.prepend(box); ui.error(box, err); }
    };
    if (location.hash) { const t = document.querySelector(location.hash); if (t) t.scrollIntoView(); }
  }
  render();
})();
