(async function () {
  const { api, fmt, esc, ui } = CW;
  const q = document.getElementById('queue'), u = document.getElementById('unscored');
  ui.skeleton(q, 5, 34); ui.skeleton(u, 2, 34);
  let pending, unscored;
  try { [pending, unscored] = await Promise.all([api('applications/?status=PENDING_REVIEW&ordering=submitted_at&page_size=100'), api('applications/?status=SUBMITTED&ordering=submitted_at&page_size=100')]); }
  catch (e) { ui.error(q, e); u.innerHTML = ''; return; }
  document.getElementById('pending-count').textContent = `${pending.count} waiting`;
  const row = r => { const p = r.latest_prediction; return `<tr onclick="location='/applications/${r.id}/#review'">
    <td class="cw-ref">${esc(r.reference)}</td><td class="fw-medium">${esc(r.applicant_name)}</td><td class="text-end tabular">${fmt.money(r.loan_amount)}</td>
    <td>${esc(r.loan_purpose)}</td><td class="text-end tabular">${r.credit_score}</td><td class="text-end tabular">${Number(r.dti_ratio).toFixed(2)}</td>
    <td>${ui.pill(p && p.recommendation)}</td><td>${ui.scoreBar(p && p.score, window.CW_THRESHOLD)}</td><td class="text-muted small">${fmt.date(r.submitted_at)}</td>
    <td class="text-end"><a class="btn btn-sm btn-primary" href="/applications/${r.id}/#review" onclick="event.stopPropagation()">Review</a></td></tr>`; };
  const head = '<thead><tr><th>Reference</th><th>Applicant</th><th class="text-end">Amount</th><th>Purpose</th><th class="text-end">Credit</th><th class="text-end">DTI</th><th>Model</th><th>Score</th><th>Submitted</th><th></th></tr></thead>';
  if (!pending.results.length) ui.empty(q, 'check2-all', 'All caught up', 'There are no applications waiting for a human decision.');
  else q.innerHTML = `<table class="table cw-table">${head}<tbody>${pending.results.map(row).join('')}</tbody></table>`;
  if (!unscored.results.length) ui.empty(u, 'cpu', 'Nothing waiting', 'Every application has a model recommendation.');
  else u.innerHTML = `<table class="table cw-table">${head}<tbody>${unscored.results.map(row).join('')}</tbody></table>`;
  const ap = pending.results.filter(r => r.latest_prediction && r.latest_prediction.recommendation === 'APPROVE').length;
  const card = (tone, icon, label, val) => `<div class="col-md-4"><div class="cw-card cw-kpi"><div class="cw-kpi-icon tone-${tone}"><i class="bi bi-${icon}"></i></div><div><div class="cw-kpi-label">${label}</div><div class="cw-kpi-value">${val}</div></div></div></div>`;
  document.getElementById('queue-kpis').innerHTML = card('pending', 'hourglass-split', 'Pending review', pending.count) + card('approve', 'hand-thumbs-up', 'Model suggests approve', ap) + card('reject', 'hand-thumbs-down', 'Model suggests reject', pending.results.length - ap);
})();
