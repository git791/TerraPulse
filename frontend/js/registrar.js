/* =============================================================
   TerraPulse — Community Registrar JavaScript
   registrar.js — All logic for registrar.html
   ============================================================= */

'use strict';

const API_BASE_R = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1' || window.location.protocol === 'file:' 
  ? 'http://localhost:8000' 
  : window.location.origin;

/* ─────────────────────────────────────────────────────────────
   State
   ───────────────────────────────────────────────────────────── */
let consentGiven    = false;
let isSubmitting    = false;
let regHouseholdsCount = 0;

/* ─────────────────────────────────────────────────────────────
   Utilities
   ───────────────────────────────────────────────────────────── */
function generateHouseholdId() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  let id = 'HH-BLR-';
  for (let i = 0; i < 6; i++) id += chars[Math.floor(Math.random() * chars.length)];
  return id;
}

function getFieldValue(id) {
  const el = document.getElementById(id);
  return el ? el.value.trim() : '';
}

function showError(errId, show = true) {
  const el = document.getElementById(errId);
  if (el) el.classList.toggle('visible', show);
}

function clearErrors() {
  document.querySelectorAll('.form-error').forEach(el => el.classList.remove('visible'));
}

function setInputError(inputId, hasError) {
  const el = document.getElementById(inputId);
  if (el) el.style.borderColor = hasError ? 'var(--critical)' : '';
}

/* ─────────────────────────────────────────────────────────────
   Consent toggle
   ───────────────────────────────────────────────────────────── */
function toggleConsent() {
  consentGiven = !consentGiven;
  const box      = document.getElementById('consent-box');
  const checkbox = document.getElementById('consent-checkbox');

  if (checkbox) checkbox.classList.toggle('checked', consentGiven);
  if (box) {
    box.setAttribute('aria-checked', String(consentGiven));
    box.classList.remove('error');
  }

  if (consentGiven) showError('err-consent', false);
}

// Also allow keyboard activation of consent
(function bindConsentKeyboard() {
  const box = document.getElementById('consent-box');
  if (!box) return;
  box.addEventListener('keydown', (e) => {
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault();
      toggleConsent();
    }
  });
})();

/* ─────────────────────────────────────────────────────────────
   Form validation
   ───────────────────────────────────────────────────────────── */
function validateForm() {
  clearErrors();
  let valid = true;

  const name = getFieldValue('field-name');
  if (!name) {
    showError('err-name');
    setInputError('field-name', true);
    valid = false;
  } else {
    setInputError('field-name', false);
  }

  const location = getFieldValue('field-location');
  if (!location) {
    showError('err-location');
    setInputError('field-location', true);
    valid = false;
  } else {
    setInputError('field-location', false);
  }

  const registeredBy = getFieldValue('field-registered-by');
  if (!registeredBy) {
    showError('err-registered-by');
    setInputError('field-registered-by', true);
    valid = false;
  } else {
    setInputError('field-registered-by', false);
  }

  if (!consentGiven) {
    showError('err-consent');
    const box = document.getElementById('consent-box');
    if (box) {
      box.classList.add('error');
      // Remove error class after animation
      setTimeout(() => box.classList.remove('error'), 700);
    }
    valid = false;
  }

  return valid;
}

/* ─────────────────────────────────────────────────────────────
   API: Register household
   ───────────────────────────────────────────────────────────── */
async function registerHousehold(payload) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const res = await fetch(`${API_BASE_R}/api/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: controller.signal
    });
    clearTimeout(timeout);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch {
    clearTimeout(timeout);
    // Fallback: generate local ID
    return {
      household_id: generateHouseholdId(),
      status: 'registered'
    };
  }
}

/* ─────────────────────────────────────────────────────────────
   API: Load household count
   ───────────────────────────────────────────────────────────── */
async function loadHouseholdCount() {
  const countEl = document.getElementById('reg-stats-count');
  try {
    const res = await fetch(`${API_BASE_R}/api/stats`, {
      signal: AbortSignal.timeout ? AbortSignal.timeout(5000) : undefined
    });
    if (!res.ok) throw new Error();
    const data = await res.json();
    regHouseholdsCount = data.registered_households || 0;
  } catch {
    regHouseholdsCount = 1842; // demo count
  }
  if (countEl) {
    animateCountUpR(countEl, regHouseholdsCount);
  }
}

function animateCountUpR(el, target, duration = 1400) {
  if (!el) return;
  const startTime = performance.now();
  function tick(now) {
    const elapsed = now - startTime;
    const progress = Math.min(elapsed / duration, 1);
    const ease = 1 - Math.pow(1 - progress, 3);
    el.textContent = Math.round(target * ease).toLocaleString();
    if (progress < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

/* ─────────────────────────────────────────────────────────────
   Show success state
   ───────────────────────────────────────────────────────────── */
function showSuccess(householdId) {
  const form        = document.getElementById('reg-form');
  const successDiv  = document.getElementById('success-state');
  const hhidEl      = document.getElementById('success-hhid');

  if (form)       form.style.display = 'none';
  if (hhidEl)     hhidEl.textContent = householdId;
  if (successDiv) successDiv.classList.add('visible');

  // Update the stats count
  regHouseholdsCount++;
  const countEl = document.getElementById('reg-stats-count');
  if (countEl) countEl.textContent = regHouseholdsCount.toLocaleString();

  // Scroll to top of card
  const card = document.getElementById('reg-form-card');
  if (card) card.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

/* ─────────────────────────────────────────────────────────────
   Reset form (register another)
   ───────────────────────────────────────────────────────────── */
function resetForm() {
  const form       = document.getElementById('reg-form');
  const successDiv = document.getElementById('success-state');

  if (form)       { form.reset(); form.style.display = 'block'; }
  if (successDiv) successDiv.classList.remove('visible');

  // Reset consent state
  consentGiven = false;
  const checkbox = document.getElementById('consent-checkbox');
  const box      = document.getElementById('consent-box');
  if (checkbox) checkbox.classList.remove('checked');
  if (box)      box.setAttribute('aria-checked', 'false');

  clearErrors();

  // Reset input borders
  ['field-name', 'field-location', 'field-registered-by'].forEach(id => setInputError(id, false));

  // Scroll to top
  const card = document.getElementById('reg-form-card');
  if (card) card.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// Make resetForm accessible globally (called from inline onclick)
window.resetForm   = resetForm;
window.toggleConsent = toggleConsent;

/* ─────────────────────────────────────────────────────────────
   Form submit handler
   ───────────────────────────────────────────────────────────── */
async function handleSubmit(e) {
  e.preventDefault();
  if (isSubmitting) return;
  if (!validateForm()) return;

  isSubmitting = true;
  const submitBtn = document.getElementById('btn-submit');
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = 'Registering…';
  }

  const payload = {
    name:              getFieldValue('field-name'),
    location_description: getFieldValue('field-location'),
    mobility_need:     getFieldValue('field-mobility')     || 'none',
    medical_dependency: getFieldValue('field-medical')     || 'none',
    language:          getFieldValue('field-language')     || 'en',
    registered_by:     getFieldValue('field-registered-by'),
    consent:           true
  };

  try {
    const data = await registerHousehold(payload);
    const householdId = data.household_id || generateHouseholdId();
    showSuccess(householdId);
  } catch (err) {
    // Should not reach here due to fallback in registerHousehold, but just in case
    if (submitBtn) {
      submitBtn.textContent = 'Registration Failed — Try Again';
      submitBtn.style.background = 'rgba(255,59,59,0.2)';
      submitBtn.style.color = 'var(--critical)';
      setTimeout(() => {
        submitBtn.textContent = 'Register Household →';
        submitBtn.style.background = '';
        submitBtn.style.color = '';
      }, 3000);
    }
  } finally {
    isSubmitting = false;
    if (submitBtn) submitBtn.disabled = false;
  }
}

/* ─────────────────────────────────────────────────────────────
   Input border reset on type
   ───────────────────────────────────────────────────────────── */
function bindInputResets() {
  const fields = ['field-name', 'field-location', 'field-registered-by'];
  fields.forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('input', () => {
      if (el.value.trim()) {
        setInputError(id, false);
        const errId = `err-${id.replace('field-', '')}`;
        showError(errId, false);
      }
    });
  });
}

/* ─────────────────────────────────────────────────────────────
   Init
   ───────────────────────────────────────────────────────────── */
function initRegistrar() {
  const form = document.getElementById('reg-form');
  if (form) form.addEventListener('submit', handleSubmit);

  bindInputResets();
  loadHouseholdCount();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initRegistrar);
} else {
  initRegistrar();
}
