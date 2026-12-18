/* Shared helpers: CSRF-aware fetch wrapper, formatting, UI states. */
(function () {
  function cookie(name) {
    const m = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
    return m ? decodeURIComponent(m.pop()) : '';
  }
  class ApiError extends Error {
    constructor(status, body) {
      const e = (body && body.error) || {};
      super(e.message || ('Request failed (' + status + ')'));
      this.status = status; this.code = e.code; this.details = e.details || {};
    }
  }
  async function api(path, opts = {}) {
    const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    if (init.method !== 'GET') init.headers['X-CSRFToken'] = cookie('csrftoken');
    let res;
    try { res = await fetch('/api/' + path.replace(/^\//, ''), init); }
    catch (e) { throw new ApiError(0, { error: { message: 'Network error — check your connection and try again.' } }); }
    if (res.status === 401) { window.location = '/login/?next=' + encodeURIComponent(location.pathname); }
    const text = await res.text();
    let body = null;
    try { body = text ? JSON.parse(text) : null; } catch (e) { body = null; }
    if (!res.ok) throw new ApiError(res.status, body);
    return body;
  }
  const nf0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
  const fmt = {
    money: v => v === null || v === undefined ? '—' : '₹' + nf0.format(Number(v)),
    num: v => v === null || v === undefined ? '—' : nf0.format(Number(v)),
    pct: (v, d = 1) => v === null || v === undefined ? '—' : (Number(v) * 100).toFixed(d) + '%',
    score: v => v === null || v === undefined ? '—' : Number(v).toFixed(2),
    date: v => v ? new Date(v).toLocaleString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—',
    day: v => v ? new Date(v).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) : '—',
  };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const STATUS = { SUBMITTED: 'Submitted', PENDING_REVIEW: 'Pending review', APPROVED: 'Approved', REJECTED: 'Rejected' };
  const REC = { APPROVE: 'Approve', REJECT: 'Reject' };
  const ui = {
    pill: (code, label) => `<span class="cw-pill ${esc(code || 'NONE')}">${esc(label || STATUS[code] || REC[code] || 'No prediction')}</span>`,
    scoreBar: (s, thr) => s === null || s === undefined ? '<span class="text-muted">—</span>' :
      `<div class="cw-score"><div class="cw-score-bar"><span style="width:${(s * 100).toFixed(1)}%;background:${s >= (thr ?? .5) ? 'var(--cw-approve)' : 'var(--cw-reject)'}"></span></div><span class="tabular fw-semibold small">${Number(s).toFixed(2)}</span></div>`,
    error: (el, err) => { el.innerHTML = `<div class="cw-error"><i class="bi bi-exclamation-triangle me-2"></i>${esc(err.message || err)}</div>`; },
    empty: (el, icon, title, text, action) => { el.innerHTML = `<div class="cw-empty"><i class="bi bi-${icon}"></i><h4>${esc(title)}</h4><p class="mb-3">${esc(text)}</p>${action || ''}</div>`; },
    skeleton: (el, rows = 4, h = 18) => { el.innerHTML = Array.from({ length: rows }, () => `<div class="cw-skeleton mb-2" style="height:${h}px"></div>`).join(''); },
    busy: (btn, on, label) => {
      if (on) { btn.dataset.label = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>${label || 'Working…'}`; }
      else { btn.disabled = false; btn.innerHTML = btn.dataset.label || btn.innerHTML; }
    },
  };
  const LABELS = {
    Credit_Score: 'Credit score', DTI_Ratio: 'Debt-to-income ratio', Applicant_Income: 'Applicant income', Coapplicant_Income: 'Co-applicant income',
    Loan_Amount: 'Loan amount', Loan_Term: 'Loan term', Existing_Loans: 'Existing loans', Savings: 'Savings', Collateral_Value: 'Collateral value',
    Age: 'Age', Dependents: 'Dependents', Total_Income: 'Combined income', Loan_To_Income: 'Loan-to-income ratio', Collateral_Coverage: 'Collateral coverage',
    Savings_To_Loan: 'Savings-to-loan', Est_Monthly_Installment: 'Est. monthly instalment', Employment_Status: 'Employment status', Loan_Purpose: 'Loan purpose',
    Property_Area: 'Property area', Education_Level: 'Education level', Employer_Category: 'Employer category',
  };
  // pending badge in sidebar
  document.addEventListener('DOMContentLoaded', () => {
    const b = document.getElementById('nav-pending');
    if (!b) return;
    api('applications/?status=PENDING_REVIEW&page_size=1').then(d => { if (d.count) { b.textContent = d.count; b.classList.remove('d-none'); } }).catch(() => {});
  });
  if (window.Chart) {
    Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
    Chart.defaults.font.size = 11.5;
    Chart.defaults.color = '#66748a';
    Chart.defaults.plugins.legend.labels.boxWidth = 10;
    Chart.defaults.plugins.legend.labels.boxHeight = 10;
    Chart.defaults.maintainAspectRatio = false;
  }
  const COLORS = { approve: '#0e9f6e', reject: '#d1435b', pending: '#e0a23a', primary: '#1d5bd8', muted: '#b6c1d3', violet: '#7a5af8', info: '#5b6b86' };
  window.CW = { api, ApiError, fmt, esc, ui, STATUS, REC, LABELS, COLORS };
})();
