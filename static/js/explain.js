/* Renders SHAP contributions and human-readable summary. */
window.CWExplain = function (el, pred, opts = {}) {
  const { esc, LABELS } = CW;
  const ex = pred.explanation || {};
  if (ex.error || !ex.contributions) { el.innerHTML = `<div class="cw-notice warn"><i class="bi bi-exclamation-circle"></i><div>${esc(ex.error || 'No explanation available for this prediction.')}</div></div>`; return; }
  const items = ex.contributions.filter(c => Math.abs(c.value) >= 0.005).slice(0, opts.top || 10);
  const max = Math.max(...items.map(c => Math.abs(c.value)), 1e-9);
  const snap = pred.input_snapshot || {};
  const show = f => {
    const v = snap[f];
    if (v === undefined || v === null || v === '') return '';
    if (typeof v === 'number') return f === 'DTI_Ratio' ? v.toFixed(2) : CW.fmt.num(v);
    return esc(v);
  };
  el.innerHTML = `
    <div class="d-flex justify-content-between small text-muted mb-1"><span><i class="bi bi-arrow-left"></i> towards rejection</span><span>towards approval <i class="bi bi-arrow-right"></i></span></div>
    ${items.map(c => `<div class="cw-contrib">
        <div><div class="fw-medium">${esc(LABELS[c.feature] || c.feature)}</div><div class="text-muted small">${show(c.feature)}</div></div>
        <div class="cw-contrib-track"><div class="cw-contrib-bar ${c.value >= 0 ? 'pos' : 'neg'}" style="width:${(Math.abs(c.value) / max * 50).toFixed(1)}%"></div></div>
        <div class="val" style="color:${c.value >= 0 ? 'var(--cw-approve)' : 'var(--cw-reject)'}">${c.value >= 0 ? '+' : '−'}${Math.abs(c.value).toFixed(2)}</div></div>`).join('')}
    <div class="form-text mt-2">Values are SHAP contributions in ${esc(ex.output_space || 'model')} units relative to the average applicant (base ${Number(ex.base_value).toFixed(2)}). Features under 0.005 are hidden.</div>
    ${ex.summary && ex.summary.length ? `<h3 class="h6 fw-semibold mt-4 mb-2">In plain language</h3><ul class="small mb-3 ps-3">${ex.summary.map(s => `<li class="mb-1">${esc(s)}</li>`).join('')}</ul>` : ''}
    <div class="cw-notice warn mt-2"><i class="bi bi-exclamation-triangle"></i><div>${esc(ex.disclaimer || 'Explanations describe model behaviour, not causal reasons.')}</div></div>`;
};
