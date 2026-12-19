(async function () {
  const { api, fmt, esc, ui, COLORS } = CW;
  const kpis = document.getElementById('kpis');
  let d;
  try { d = await api('dashboard/summary/'); }
  catch (e) { kpis.innerHTML = ''; ui.error(document.getElementById('dash-error'), e); return; }
  const t = d.totals;
  document.getElementById('generated').textContent = 'updated ' + fmt.date(d.generated_at);
  const card = (icon, tone, label, value, foot, href) => `<div class="col-6 col-xl"><a class="text-reset text-decoration-none" href="${href}"><div class="cw-card cw-kpi">
      <div class="cw-kpi-icon tone-${tone}"><i class="bi bi-${icon}"></i></div>
      <div><div class="cw-kpi-label">${label}</div><div class="cw-kpi-value tabular">${value}</div><div class="cw-kpi-foot">${foot}</div></div></div></a></div>`;
  const predicted = t.model_approve + t.model_reject;
  kpis.innerHTML = [
    card('folder2-open', 'primary', 'Total applications', fmt.num(t.applications), `${fmt.num(t.predictions_run)} model runs`, '/applications/'),
    card('hand-thumbs-up', 'approve', 'Model: approve', fmt.num(t.model_approve), predicted ? fmt.pct(t.model_approve / predicted) + ' of scored' : 'none scored yet', '/applications/?recommendation=APPROVE'),
    card('hand-thumbs-down', 'reject', 'Model: reject', fmt.num(t.model_reject), predicted ? fmt.pct(t.model_reject / predicted) + ' of scored' : 'none scored yet', '/applications/?recommendation=REJECT'),
    card('hourglass-split', 'pending', 'Pending human review', fmt.num(t.pending_review), `${fmt.num(t.awaiting_prediction)} awaiting a model score`, '/reviews/'),
    card('check2-circle', 'info', 'Final decisions', fmt.num(t.human_approved + t.human_rejected), `${fmt.num(t.human_approved)} approved · ${fmt.num(t.human_rejected)} rejected`, '/applications/?status=APPROVED,REJECTED'),
  ].join('');

  if (!t.applications) {
    ['chart-status', 'chart-rec', 'chart-purpose', 'chart-score'].forEach(id => { const c = document.getElementById(id).parentElement; ui.empty(c, 'inbox', 'No data yet', 'Submit an application to populate this chart.'); });
  } else {
    const sc = d.status_counts;
    new Chart(document.getElementById('chart-status'), { type: 'doughnut', data: { labels: ['Submitted', 'Pending review', 'Approved', 'Rejected'],
      datasets: [{ data: [sc.SUBMITTED || 0, sc.PENDING_REVIEW || 0, sc.APPROVED || 0, sc.REJECTED || 0], backgroundColor: [COLORS.muted, COLORS.pending, COLORS.approve, COLORS.reject], borderWidth: 2, borderColor: '#fff' }] },
      options: { cutout: '68%', plugins: { legend: { position: 'right' } } } });
    new Chart(document.getElementById('chart-rec'), { type: 'doughnut', data: { labels: ['Approve', 'Reject', 'Not scored'],
      datasets: [{ data: [t.model_approve, t.model_reject, t.awaiting_prediction], backgroundColor: [COLORS.approve, COLORS.reject, COLORS.muted], borderWidth: 2, borderColor: '#fff' }] },
      options: { cutout: '68%', plugins: { legend: { position: 'right' } } } });
    const p = d.by_loan_purpose;
    new Chart(document.getElementById('chart-purpose'), { type: 'bar', data: { labels: p.map(r => r.group),
      datasets: [{ label: 'Model: approve', data: p.map(r => r.model_approve), backgroundColor: COLORS.approve, borderRadius: 6, maxBarThickness: 64 },
                 { label: 'Model: reject', data: p.map(r => r.predicted - r.model_approve), backgroundColor: COLORS.reject, borderRadius: 6, maxBarThickness: 64 },
                 { label: 'Not scored', data: p.map(r => r.total - r.predicted), backgroundColor: COLORS.muted, borderRadius: 6, maxBarThickness: 64 }] },
      options: { scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, ticks: { precision: 0 }, grid: { color: '#eef1f6' } } }, plugins: { legend: { position: 'bottom' } } } });
    const h = d.score_histogram;
    new Chart(document.getElementById('chart-score'), { type: 'bar', data: { labels: h.bins,
      datasets: [{ label: 'Applications', data: h.counts, backgroundColor: h.bins.map((_, i) => i / 10 >= Math.floor((window.CW_THRESHOLD || .5) * 10) / 10 ? COLORS.approve + 'cc' : COLORS.reject + 'cc'), borderRadius: 5 }] },
      options: { plugins: { legend: { display: false } }, scales: { x: { grid: { display: false }, title: { display: true, text: 'model score' } }, y: { ticks: { precision: 0 }, grid: { color: '#eef1f6' } } } } });
  }

  const rs = document.getElementById('review-stats');
  if (!t.reviews_recorded) ui.empty(rs, 'person-check', 'No reviews yet', 'Final decisions recorded by loan officers will appear here.', '<a class="btn btn-sm btn-primary" href="/reviews/">Open review queue</a>');
  else rs.innerHTML = `
    <div class="d-flex align-items-end gap-2 mb-1"><div class="cw-kpi-value tabular">${fmt.pct(t.human_model_agreement_rate, 0)}</div><div class="text-muted small mb-1">officer–model agreement</div></div>
    <div class="cw-score-bar mb-3" style="height:8px"><span style="width:${(t.human_model_agreement_rate * 100).toFixed(1)}%;background:var(--cw-primary)"></span></div>
    <dl class="cw-kv" style="grid-template-columns:1fr 1fr">
      <div><dt>Approved by officer</dt><dd class="text-success">${fmt.num(t.human_approved)}</dd></div>
      <div><dt>Rejected by officer</dt><dd style="color:var(--cw-reject)">${fmt.num(t.human_rejected)}</dd></div>
      <div><dt>Reviews recorded</dt><dd>${fmt.num(t.reviews_recorded)}</dd></div>
      <div><dt>Admin overrides</dt><dd>${fmt.num(t.overrides)}</dd></div>
    </dl>`;

  const rec = document.getElementById('recent');
  if (!d.recent.length) ui.empty(rec, 'inbox', 'No applications yet', 'Applications you submit will appear here.', '<a class="btn btn-sm btn-primary" href="/applications/new/">New application</a>');
  else rec.innerHTML = `<table class="table cw-table"><thead><tr><th>Reference</th><th>Applicant</th><th class="text-end">Amount</th><th>Purpose</th><th>Model</th><th>Score</th><th>Status</th><th>Submitted</th></tr></thead><tbody>
    ${d.recent.map(r => `<tr onclick="location='/applications/${r.id}/'"><td class="cw-ref">${esc(r.reference)}</td><td class="fw-medium">${esc(r.applicant_name)}</td>
      <td class="text-end tabular">${fmt.money(r.loan_amount)}</td><td>${esc(r.loan_purpose)}</td><td>${ui.pill(r.rec)}</td><td>${ui.scoreBar(r.score, window.CW_THRESHOLD)}</td><td>${ui.pill(r.status)}</td><td class="text-muted small">${fmt.date(r.submitted_at)}</td></tr>`).join('')}
    </tbody></table>`;
})();
