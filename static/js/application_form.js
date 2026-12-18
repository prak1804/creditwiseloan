(function () {
  const { api, fmt, ui, esc } = CW;
  const form = document.getElementById('app-form'), btn = document.getElementById('submit-btn'), errBox = document.getElementById('form-error');
  const NUM = ['applicant_income', 'coapplicant_income', 'age', 'dependents', 'credit_score', 'existing_loans', 'dti_ratio', 'savings', 'collateral_value', 'loan_amount', 'loan_term'];
  const v = n => form.elements[n].value;
  const num = n => v(n) === '' ? null : Number(v(n));

  function snapshot() {
    const inc = (num('applicant_income') || 0) + (num('coapplicant_income') || 0), amt = num('loan_amount'), term = num('loan_term'), col = num('collateral_value');
    document.getElementById('s-income').textContent = inc ? fmt.money(inc) + '/mo' : '—';
    document.getElementById('s-lti').textContent = inc && amt ? (amt / (inc * 12)).toFixed(2) + '×' : '—';
    document.getElementById('s-cov').textContent = amt && col !== null ? (col / amt).toFixed(2) + '×' : '—';
    document.getElementById('s-emi').textContent = amt && term ? fmt.money(amt / term) + '/mo' : '—';
  }
  form.addEventListener('input', e => { e.target.classList.remove('is-invalid'); snapshot(); });
  form.addEventListener('change', snapshot);

  function clientValidate() {
    let ok = true, first = null;
    for (const el of form.querySelectorAll('input[name],select[name]')) {
      el.classList.remove('is-invalid');
      let valid = el.checkValidity();
      if (el.name === 'applicant_name' && el.value.trim().length < 2) valid = false;
      if (!valid) { el.classList.add('is-invalid'); ok = false; first = first || el; }
    }
    if (first) first.focus();
    return ok;
  }
  function showServerErrors(err) {
    const details = (err.details && typeof err.details === 'object') ? err.details : {};
    let unmatched = [];
    for (const [k, msgs] of Object.entries(details)) {
      const el = form.elements[k], fb = form.querySelector(`.invalid-feedback[data-for="${k}"]`);
      const msg = Array.isArray(msgs) ? msgs.join(' ') : String(msgs);
      if (el && fb) { el.classList.add('is-invalid'); fb.textContent = msg; } else unmatched.push(msg);
    }
    errBox.innerHTML = `<div class="cw-error mb-2"><i class="bi bi-exclamation-triangle me-2"></i>${esc(err.message)}${unmatched.length ? ' ' + esc(unmatched.join(' ')) : ''}</div>`;
    errBox.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  form.addEventListener('submit', async e => {
    e.preventDefault(); errBox.innerHTML = '';
    if (!clientValidate()) { errBox.innerHTML = '<div class="cw-error mb-2"><i class="bi bi-exclamation-triangle me-2"></i>Please correct the highlighted fields.</div>'; return; }
    const body = {};
    for (const el of form.querySelectorAll('input[name],select[name]')) body[el.name] = NUM.includes(el.name) ? Number(el.value) : el.value.trim();
    ui.busy(btn, true, 'Saving application…');
    let app;
    try { app = await api('applications/', { method: 'POST', body }); }
    catch (err) { ui.busy(btn, false); showServerErrors(err); return; }
    if (!document.getElementById('run-model').checked) { location = `/applications/${app.id}/`; return; }
    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Running model…';
    try { await api(`applications/${app.id}/predict/`, { method: 'POST' }); location = `/applications/${app.id}/result/`; }
    catch (err) { location = `/applications/${app.id}/?predict_error=${encodeURIComponent(err.message)}`; }
  });

  document.getElementById('fill-example').onclick = () => {
    const sample = { applicant_name: 'Sample Applicant', applicant_email: '', age: 34, dependents: 1, education_level: 'Graduate', gender: 'Female', marital_status: 'Married',
      employment_status: 'Salaried', employer_category: 'Private', property_area: 'Urban', applicant_income: 14500, coapplicant_income: 4200,
      credit_score: 742, existing_loans: 1, dti_ratio: 0.24, savings: 12500, collateral_value: 30000, loan_amount: 22000, loan_term: 48, loan_purpose: 'Home' };
    for (const [k, val] of Object.entries(sample)) if (form.elements[k]) { form.elements[k].value = val; form.elements[k].classList.remove('is-invalid'); }
    snapshot();
  };
})();
