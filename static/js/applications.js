(function () {
  const { api, fmt, esc, ui } = CW;
  const form = document.getElementById('filters'), table = document.getElementById('table'), pager = document.getElementById('pager');
  const qs = new URLSearchParams(location.search);
  for (const [k, v] of qs) if (form.elements[k]) form.elements[k].value = v;
  let page = Number(qs.get('page') || 1), timer = null, seq = 0;

  async function load() {
    const params = new URLSearchParams();
    for (const el of form.elements) if (el.name && el.value) params.set(el.name, el.value);
    if (page > 1) params.set('page', page);
    history.replaceState(null, '', '?' + params.toString());
    ui.skeleton(table, 6, 34); pager.innerHTML = '';
    const my = ++seq;
    let d;
    try { d = await api('applications/?' + params.toString()); }
    catch (e) { if (my === seq) ui.error(table, e); return; }
    if (my !== seq) return;
    if (!d.results.length) {
      const filtered = [...params.keys()].some(k => k !== 'ordering' && k !== 'page');
      ui.empty(table, filtered ? 'funnel' : 'inbox', filtered ? 'No matching applications' : 'No applications yet',
        filtered ? 'Try clearing a filter or changing your search.' : 'Create the first application to get started.',
        filtered ? '' : '<a class="btn btn-sm btn-primary" href="/applications/new/">New application</a>');
      return;
    }
    table.innerHTML = `<table class="table cw-table"><thead><tr><th>Reference</th><th>Applicant</th><th class="text-end">Loan amount</th><th>Purpose</th><th class="text-end">Credit score</th><th>Model</th><th>Score</th><th>Status</th><th>Submitted</th></tr></thead><tbody>
      ${d.results.map(r => { const p = r.latest_prediction; return `<tr onclick="location='/applications/${r.id}/'" tabindex="0" onkeydown="if(event.key==='Enter')location='/applications/${r.id}/'">
        <td class="cw-ref">${esc(r.reference)}</td>
        <td><div class="fw-medium">${esc(r.applicant_name)}</div><div class="text-muted small">${esc(r.employment_status)} · ${esc(r.property_area)}${r.source === 'CSV_IMPORT' ? ' · <span title="Imported from dataset">dataset</span>' : ''}</div></td>
        <td class="text-end tabular">${fmt.money(r.loan_amount)}<div class="text-muted small">${r.loan_term} mo</div></td>
        <td>${esc(r.loan_purpose)}</td><td class="text-end tabular">${r.credit_score}</td>
        <td>${ui.pill(p && p.recommendation)}</td><td>${ui.scoreBar(p && p.score, window.CW_THRESHOLD)}</td>
        <td>${ui.pill(r.status)}</td><td class="text-muted small">${fmt.date(r.submitted_at)}</td></tr>`; }).join('')}
    </tbody></table>`;
    const pages = Math.max(1, Math.ceil(d.count / 20));
    pager.innerHTML = `<span class="text-muted small">${fmt.num(d.count)} application${d.count === 1 ? '' : 's'} · page ${page} of ${pages}</span>
      <div class="btn-group"><button class="btn btn-sm btn-light border" ${d.previous ? '' : 'disabled'} data-p="-1"><i class="bi bi-chevron-left"></i> Prev</button>
      <button class="btn btn-sm btn-light border" ${d.next ? '' : 'disabled'} data-p="1">Next <i class="bi bi-chevron-right"></i></button></div>`;
    pager.querySelectorAll('button[data-p]').forEach(b => b.onclick = () => { page += Number(b.dataset.p); load(); });
  }
  form.addEventListener('input', e => { page = 1; clearTimeout(timer); timer = setTimeout(load, e.target.type === 'search' ? 300 : 0); });
  form.addEventListener('submit', e => { e.preventDefault(); load(); });
  document.getElementById('reset').onclick = () => { form.reset(); page = 1; load(); };
  load();
})();
