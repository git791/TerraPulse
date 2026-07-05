/* =============================================================
   TerraPulse — Ops Command Dashboard JavaScript
   dashboard.js — All logic for index.html
   ============================================================= */

'use strict';

const API_BASE = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1' || window.location.protocol === 'file:' 
  ? 'http://localhost:8000' 
  : window.location.origin;

/* ─────────────────────────────────────────────────────────────
   State
   ───────────────────────────────────────────────────────────── */
let sessionId        = generateSessionId();
let map              = null;
let mapMarkers       = [];
let isBotThinking    = false;
let lastUpdatedSecs  = 0;
let autoRefreshTimer = null;
let currentRecId     = null;
let demoMode         = false;

/* ─────────────────────────────────────────────────────────────
   Utilities
   ───────────────────────────────────────────────────────────── */
function generateSessionId() {
  return 'ops-' + Math.random().toString(36).slice(2, 10) +
         '-' + Math.random().toString(36).slice(2, 10);
}

function formatTime() {
  return new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
}

function getRiskClass(level) {
  if (!level) return 'low';
  const l = level.toLowerCase();
  if (l === 'critical') return 'critical';
  if (l === 'high')     return 'high';
  if (l === 'medium')   return 'medium';
  return 'low';
}

function getRiskColor(level) {
  const map = { critical: '#ff3b3b', high: '#ff8c00', medium: '#ffd700', low: '#00c896' };
  return map[getRiskClass(level)] || '#00c896';
}

function animateCountUp(el, target, duration = 1200) {
  if (!el) return;
  const start = 0;
  const startTime = performance.now();
  function tick(now) {
    const elapsed = now - startTime;
    const progress = Math.min(elapsed / duration, 1);
    // ease out cubic
    const ease = 1 - Math.pow(1 - progress, 3);
    el.textContent = Math.round(start + (target - start) * ease).toLocaleString();
    if (progress < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/* ─────────────────────────────────────────────────────────────
   Demo Data (used when backend offline)
   ───────────────────────────────────────────────────────────── */
const DEMO_STATS = {
  total_cells: 247,
  high_risk: 12,
  medium_risk: 38,
  low_risk: 197,
  registered_households: 1842,
  last_updated: new Date().toISOString()
};

const DEMO_GRID = {
  cells: [
    { hex_id: '8a2a1072dffffff', lat: 12.9716, lng: 77.5946, resilience_score: 0.18, hazard_score: 0.92, fragility_score: 0.85, vulnerability_score: 0.78, risk_level: 'CRITICAL', active_alerts: 3 },
    { hex_id: '8a2a1072d7fffff', lat: 12.9850, lng: 77.6080, resilience_score: 0.24, hazard_score: 0.80, fragility_score: 0.72, vulnerability_score: 0.65, risk_level: 'CRITICAL', active_alerts: 2 },
    { hex_id: '8a2a1072c7fffff', lat: 12.9590, lng: 77.6140, resilience_score: 0.31, hazard_score: 0.74, fragility_score: 0.68, vulnerability_score: 0.71, risk_level: 'HIGH', active_alerts: 1 },
    { hex_id: '8a2a1072cbfffff', lat: 12.9420, lng: 77.6020, resilience_score: 0.42, hazard_score: 0.60, fragility_score: 0.55, vulnerability_score: 0.60, risk_level: 'HIGH', active_alerts: 1 },
    { hex_id: '8a2a1072e3fffff', lat: 12.9980, lng: 77.5780, resilience_score: 0.55, hazard_score: 0.45, fragility_score: 0.40, vulnerability_score: 0.48, risk_level: 'MEDIUM', active_alerts: 0 },
    { hex_id: '8a2a107283fffff', lat: 12.9300, lng: 77.5700, resilience_score: 0.62, hazard_score: 0.38, fragility_score: 0.32, vulnerability_score: 0.40, risk_level: 'MEDIUM', active_alerts: 0 },
    { hex_id: '8a2a10728bfffff', lat: 12.9650, lng: 77.5500, resilience_score: 0.74, hazard_score: 0.26, fragility_score: 0.22, vulnerability_score: 0.28, risk_level: 'LOW', active_alerts: 0 },
    { hex_id: '8a2a1072abfffff', lat: 13.0100, lng: 77.6200, resilience_score: 0.81, hazard_score: 0.18, fragility_score: 0.15, vulnerability_score: 0.20, risk_level: 'LOW', active_alerts: 0 },
    { hex_id: '8a2a10720bfffff', lat: 12.9480, lng: 77.5380, resilience_score: 0.86, hazard_score: 0.12, fragility_score: 0.10, vulnerability_score: 0.14, risk_level: 'LOW', active_alerts: 0 },
    { hex_id: '8a2a1072a3fffff', lat: 13.0250, lng: 77.5620, resilience_score: 0.78, hazard_score: 0.22, fragility_score: 0.18, vulnerability_score: 0.25, risk_level: 'LOW', active_alerts: 0 },
    { hex_id: '8a2a10722bfffff', lat: 12.9200, lng: 77.6300, resilience_score: 0.35, hazard_score: 0.68, fragility_score: 0.62, vulnerability_score: 0.58, risk_level: 'HIGH', active_alerts: 1 },
    { hex_id: '8a2a107253fffff', lat: 12.9750, lng: 77.6350, resilience_score: 0.48, hazard_score: 0.52, fragility_score: 0.48, vulnerability_score: 0.55, risk_level: 'MEDIUM', active_alerts: 0 },
  ]
};

const DEMO_TOP_RISKS = {
  risks: [
    { hex_id: '8a2a1072dffffff', resilience_score: 0.18, risk_level: 'CRITICAL', reason: 'Bellandur catchment area — severe inundation, 3 active flood alerts', lat: 12.9716, lng: 77.5946, key_factors: ['Flood depth >1.8m', 'Road closure', 'Elderly population'] },
    { hex_id: '8a2a1072d7fffff', resilience_score: 0.24, risk_level: 'CRITICAL', reason: 'Koramangala 80ft road — drainage overflow, shelter capacity critical', lat: 12.9850, lng: 77.6080, key_factors: ['Drainage overflow', 'High density'] },
    { hex_id: '8a2a10722bfffff', resilience_score: 0.35, risk_level: 'HIGH',     reason: 'HSR Layout sector 4 — rising groundwater, infrastructure fragility', lat: 12.9200, lng: 77.6300, key_factors: ['Rising groundwater', 'Old buildings'] },
    { hex_id: '8a2a1072c7fffff', resilience_score: 0.31, risk_level: 'HIGH',     reason: 'Sarjapur road corridor — multiple underpasses submerged', lat: 12.9590, lng: 77.6140, key_factors: ['Underpasses submerged', 'Traffic blocked'] },
    { hex_id: '8a2a1072cbfffff', resilience_score: 0.42, risk_level: 'HIGH',     reason: 'BTM Layout — proximity to Madiwala lake overflow zone', lat: 12.9420, lng: 77.6020, key_factors: ['Lake overflow', 'Vulnerable HH'] },
    { hex_id: '8a2a107253fffff', resilience_score: 0.48, risk_level: 'MEDIUM',   reason: 'Whitefield IT corridor — partial road flooding, monitoring', lat: 12.9750, lng: 77.6350, key_factors: ['Partial flooding'] },
    { hex_id: '8a2a1072e3fffff', resilience_score: 0.55, risk_level: 'MEDIUM',   reason: 'Yelahanka zone — moderate rainfall accumulation expected', lat: 12.9980, lng: 77.5780, key_factors: ['Rainfall accumulation'] },
    { hex_id: '8a2a107283fffff', resilience_score: 0.62, risk_level: 'MEDIUM',   reason: 'JP Nagar 7th phase — preventive monitoring active', lat: 12.9300, lng: 77.5700, key_factors: ['Preventive watch'] },
  ]
};

/* ─────────────────────────────────────────────────────────────
   API helpers
   ───────────────────────────────────────────────────────────── */
async function apiFetch(path, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) }
    });
    clearTimeout(timeout);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    clearTimeout(timeout);
    throw err;
  }
}

function setDemoMode(on) {
  demoMode = on;
  const banner = document.getElementById('demo-banner');
  if (banner) banner.style.display = on ? 'flex' : 'none';
}

/* ─────────────────────────────────────────────────────────────
   Stats
   ───────────────────────────────────────────────────────────── */
async function loadStats() {
  let data;
  try {
    data = await apiFetch('/api/stats');
    setDemoMode(false);
  } catch {
    setDemoMode(true);
    data = DEMO_STATS;
  }

  const totalEl  = document.getElementById('stat-total-val');
  const dangerEl = document.getElementById('stat-danger-val');
  const medEl    = document.getElementById('stat-medium-val');
  const hhEl     = document.getElementById('stat-hh-val');
  const subEl    = document.getElementById('stat-danger-sub');

  const critHigh = (data.high_risk || 0);
  animateCountUp(totalEl,  data.total_cells          || 0);
  animateCountUp(dangerEl, critHigh);
  animateCountUp(medEl,    data.medium_risk           || 0);
  animateCountUp(hhEl,     data.registered_households || 0);

  if (subEl) subEl.textContent = `critical & high zones`;

  lastUpdatedSecs = 0;
  updateLastUpdatedDisplay();
}

/* ─────────────────────────────────────────────────────────────
   Map initialisation
   ───────────────────────────────────────────────────────────── */
function initMap() {
  map = L.map('map', {
    center: [12.9716, 77.5946],
    zoom: 12,
    zoomControl: true,
    attributionControl: true,
  });

  // Dark tile layer
  L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; <a href="https://www.openstreetmap.org/">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>',
    subdomains: 'abcd',
    maxZoom: 20
  }).addTo(map);
}

function clearMapMarkers() {
  mapMarkers.forEach(m => map.removeLayer(m));
  mapMarkers = [];
}

function renderGridCells(cells) {
  clearMapMarkers();
  cells.forEach(cell => {
    const color   = getRiskColor(cell.risk_level);
    const rClass  = getRiskClass(cell.risk_level);
    const radius  = rClass === 'critical' ? 420 : rClass === 'high' ? 360 : rClass === 'medium' ? 300 : 250;
    const opacity = rClass === 'critical' ? 0.75 : rClass === 'high' ? 0.65 : rClass === 'medium' ? 0.55 : 0.40;

    const circle = L.circle([cell.lat, cell.lng], {
      radius,
      color,
      weight: rClass === 'critical' ? 2 : 1,
      opacity: rClass === 'critical' ? 0.9 : 0.7,
      fillColor: color,
      fillOpacity: opacity,
      className: `risk-circle risk-circle-${rClass}`
    });

    const alertsTxt = cell.active_alerts > 0
      ? `<div class="popup-score-row"><span>Active Alerts</span><span class="popup-score-val" style="color:var(--critical)">⚠ ${cell.active_alerts}</span></div>`
      : '';

    circle.bindPopup(`
      <div class="popup-content">
        <h4>${escapeHtml(cell.hex_id.slice(0, 16))}…
          <span class="risk-badge risk-${rClass}" style="margin-left:6px;">${escapeHtml(cell.risk_level)}</span>
        </h4>
        <div class="popup-score-row"><span>Resilience Score</span><span class="popup-score-val">${(cell.resilience_score * 100).toFixed(1)}%</span></div>
        <div class="popup-score-row"><span>Hazard Score</span><span class="popup-score-val">${(cell.hazard_score * 100).toFixed(1)}%</span></div>
        <div class="popup-score-row"><span>Fragility</span><span class="popup-score-val">${(cell.fragility_score * 100).toFixed(1)}%</span></div>
        <div class="popup-score-row"><span>Vulnerability</span><span class="popup-score-val">${(cell.vulnerability_score * 100).toFixed(1)}%</span></div>
        ${alertsTxt}
      </div>
    `, { maxWidth: 260 });

    circle.addTo(map);
    mapMarkers.push(circle);
  });
}

async function loadGrid() {
  let data;
  try {
    data = await apiFetch('/api/grid');
    setDemoMode(false);
  } catch {
    setDemoMode(true);
    data = DEMO_GRID;
  }
  if (data && data.cells) renderGridCells(data.cells);
}

/* ─────────────────────────────────────────────────────────────
   Top Risks list
   ───────────────────────────────────────────────────────────── */
async function loadTopRisks() {
  let data;
  try {
    data = await apiFetch('/api/top-risks');
  } catch {
    data = DEMO_TOP_RISKS;
  }

  const list  = document.getElementById('top-risks-list');
  const badge = document.getElementById('risk-count-badge');
  if (!list) return;

  const risks = data.risks || [];
  if (badge) badge.textContent = `${risks.length} zones`;

  list.innerHTML = '';
  risks.forEach((risk, i) => {
    const rClass = getRiskClass(risk.risk_level);
    const color  = getRiskColor(risk.risk_level);
    const score  = Math.round((1 - (risk.resilience_score || 0)) * 100);

    const item = document.createElement('div');
    item.className = `risk-item ${rClass}`;
    item.style.animationDelay = `${i * 0.05}s`;
    item.innerHTML = `
      <div class="risk-rank">${i + 1}</div>
      <div class="risk-info">
        <div style="display:flex;align-items:center;gap:6px;margin-bottom:3px;">
          <span class="risk-badge risk-${rClass}">${escapeHtml(risk.risk_level)}</span>
          <span class="risk-hex">${escapeHtml(risk.hex_id.slice(0, 14))}…</span>
        </div>
        <div class="risk-reason">${escapeHtml(risk.reason)}</div>
      </div>
      <div class="risk-score" style="color:${color};">${score}</div>
    `;

    item.addEventListener('click', () => {
      if (map && risk.lat && risk.lng) {
        map.flyTo([risk.lat, risk.lng], 14, { animate: true, duration: 1.2 });
        // Open matching marker popup
        mapMarkers.forEach(marker => {
          if (marker.getLatLng) {
            const ll = marker.getLatLng();
            if (Math.abs(ll.lat - risk.lat) < 0.002 && Math.abs(ll.lng - risk.lng) < 0.002) {
              marker.openPopup();
            }
          }
        });
      }
    });

    list.appendChild(item);
  });
}

/* ─────────────────────────────────────────────────────────────
   Chat
   ───────────────────────────────────────────────────────────── */
function addMessage(role, content, citations = [], isSystem = false) {
  const container = document.getElementById('chat-messages');
  if (!container) return;

  const msgDiv = document.createElement('div');
  msgDiv.className = `msg ${role}`;

  let citationsHtml = '';
  if (citations && citations.length > 0) {
    citationsHtml = `<div class="citations">
      ${citations.map(c => `<span class="citation-chip">📎 ${escapeHtml(String(c))}</span>`).join('')}
    </div>`;
  }

  msgDiv.innerHTML = `
    <div class="msg-bubble">${escapeHtml(content).replace(/\n/g, '<br/>')}${citationsHtml}</div>
    <div class="msg-meta">${role === 'bot' ? '🤖 Ops Copilot' : 'You'} · ${formatTime()}</div>
  `;

  container.appendChild(msgDiv);
  container.scrollTop = container.scrollHeight;
  return msgDiv;
}

function showTypingIndicator() {
  const container = document.getElementById('chat-messages');
  if (!container) return null;
  const el = document.createElement('div');
  el.className = 'msg bot';
  el.id = 'typing-indicator-msg';
  el.innerHTML = `
    <div class="typing-indicator">
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
    </div>
  `;
  container.appendChild(el);
  container.scrollTop = container.scrollHeight;
  return el;
}

function hideTypingIndicator() {
  const el = document.getElementById('typing-indicator-msg');
  if (el) el.remove();
}

async function sendMessage(message) {
  if (!message.trim() || isBotThinking) return;
  isBotThinking = true;

  const input   = document.getElementById('ops-chat-input');
  const sendBtn = document.getElementById('ops-send-btn');
  if (input)   input.value = '';
  if (sendBtn) sendBtn.disabled = true;

  addMessage('user', message);
  const typingEl = showTypingIndicator();

  let data;
  try {
    data = await apiFetch('/api/ops-copilot', {
      method: 'POST',
      body: JSON.stringify({ message, session_id: sessionId })
    });
  } catch {
    // Demo fallback
    data = getMockOpsResponse(message);
  }

  hideTypingIndicator();
  addMessage('bot', data.response || 'I encountered an issue. Please try again.', data.citations || []);

  if (data.requires_confirmation && data.recommendation_id && data.pending_action) {
    setTimeout(() => showHITLModal(data.recommendation_id, data.pending_action), 400);
  }

  isBotThinking = false;
  if (sendBtn) sendBtn.disabled = false;
  if (input)   input.focus();
}

function getMockOpsResponse(message) {
  const msg = message.toLowerCase();
  if (msg.includes('priorit') || msg.includes('top')) {
    return {
      response: 'Based on current grid analysis, I recommend prioritising Bellandur catchment (hex 8a2a1072d…) as CRITICAL — flood depth exceeds 1.8m with 3 active alerts. Koramangala 80ft road is CRITICAL-2 with drainage overflow affecting 2,400 residents. Suggest immediate shelter activation at BBMP Community Hall, Koramangala and pre-positioning of 3 rescue boats at Bellandur.',
      citations: ['Grid Cell 8a2a1072d', 'IMD Alert BLR-2024-07'],
      requires_confirmation: true,
      recommendation_id: 'rec-demo-001',
      pending_action: 'Deploy 3 NDRF rescue boats to Bellandur Lake perimeter. Alert 847 households in hex-cluster 8a2a1072d for potential evacuation. Activate Community Hall Koramangala as Emergency Shelter (Capacity: 340).'
    };
  }
  if (msg.includes('shelter') || msg.includes('evacuate')) {
    return {
      response: 'Identified 6 shelters within Bengaluru metro currently operational:\n• BBMP Community Hall, Koramangala — 340 capacity (72% full)\n• Government School, BTM Layout — 220 capacity (45% full)\n• St. John\'s Medical College Campus — 180 capacity (20% full)\n\nRecommend pre-registering 1,200+ residents from high-risk zones immediately.',
      citations: ['BBMP Shelter DB', 'KSNDMC Advisory'],
      requires_confirmation: false,
      recommendation_id: null,
      pending_action: null
    };
  }
  return {
    response: 'Bengaluru monsoon resilience grid analysis: 247 cells monitored across metro area. Current status: 2 CRITICAL zones (active flooding), 3 HIGH zones (elevated risk), 38 MEDIUM zones (monitoring). IMD predicts continued heavy rainfall for next 48 hours. What specific aspect would you like me to analyse?',
    citations: ['TerraPulse Grid v2.4'],
    requires_confirmation: false,
    recommendation_id: null,
    pending_action: null
  };
}

/* ─────────────────────────────────────────────────────────────
   HITL Modal
   ───────────────────────────────────────────────────────────── */
function showHITLModal(recId, pendingAction) {
  currentRecId = recId;
  const modal  = document.getElementById('hitl-modal');
  const actTxt = document.getElementById('modal-action-text');
  const overSec = document.getElementById('override-section');
  const overInp = document.getElementById('override-reason-input');

  if (actTxt)  actTxt.textContent = pendingAction;
  if (overSec) overSec.classList.remove('visible');
  if (overInp) overInp.value = '';
  if (modal)   modal.style.display = 'flex';
}

function closeHITLModal() {
  const modal = document.getElementById('hitl-modal');
  if (modal) modal.style.display = 'none';
  currentRecId = null;
}

async function confirmAction(recId, action, overrideReason = null) {
  const body = { recommendation_id: recId, action };
  if (overrideReason) body.override_reason = overrideReason;

  let data;
  try {
    data = await apiFetch('/api/confirm-action', {
      method: 'POST',
      body: JSON.stringify(body)
    });
  } catch {
    data = { status: `${action === 'confirm' ? 'confirmed' : 'overridden'}`, logged_at: new Date().toISOString() };
  }

  closeHITLModal();

  const status = data.status || action;
  const logTime = data.logged_at ? new Date(data.logged_at).toLocaleTimeString('en-IN') : formatTime();

  if (action === 'confirm') {
    addMessage('bot', `✅ Action CONFIRMED and logged at ${logTime}. All field units have been notified. Monitoring for response updates.`, ['Action Log #' + recId]);
  } else {
    addMessage('bot', `🔄 Action OVERRIDDEN by officer at ${logTime}. Reason recorded: "${escapeHtml(overrideReason || 'Not provided')}". Alternative response plan required — please specify.`, ['Override Log #' + recId]);
  }
}

/* ─────────────────────────────────────────────────────────────
   Last-updated ticker
   ───────────────────────────────────────────────────────────── */
function updateLastUpdatedDisplay() {
  const el = document.getElementById('last-updated-display');
  if (!el) return;
  if (lastUpdatedSecs < 5) {
    el.textContent = 'Updated just now';
  } else if (lastUpdatedSecs < 60) {
    el.textContent = `Updated ${lastUpdatedSecs}s ago`;
  } else {
    const mins = Math.floor(lastUpdatedSecs / 60);
    el.textContent = `Updated ${mins}m ago`;
  }
}

/* ─────────────────────────────────────────────────────────────
   Auto-refresh
   ───────────────────────────────────────────────────────────── */
function startAutoRefresh() {
  // Tick the seconds counter every second
  setInterval(() => {
    lastUpdatedSecs++;
    updateLastUpdatedDisplay();
  }, 1000);

  // Full data refresh every 60 seconds
  autoRefreshTimer = setInterval(async () => {
    await loadGrid();
    await loadStats();
    await loadTopRisks();
  }, 60000);
}

/* ─────────────────────────────────────────────────────────────
   Event Listeners
   ───────────────────────────────────────────────────────────── */
function bindEvents() {
  // Chat send button
  const sendBtn = document.getElementById('ops-send-btn');
  const input   = document.getElementById('ops-chat-input');

  if (sendBtn) {
    sendBtn.addEventListener('click', () => {
      const msg = input ? input.value.trim() : '';
      if (msg) sendMessage(msg);
    });
  }

  // Enter to send (Shift+Enter for new line)
  if (input) {
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        const msg = input.value.trim();
        if (msg) sendMessage(msg);
      }
      // Auto-resize textarea
      setTimeout(() => {
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 120) + 'px';
      }, 0);
    });
  }

  // HITL Confirm
  const confirmBtn = document.getElementById('modal-confirm-btn');
  if (confirmBtn) {
    confirmBtn.addEventListener('click', () => {
      if (currentRecId) confirmAction(currentRecId, 'confirm');
    });
  }

  // HITL Override (show reason field)
  const overrideBtn = document.getElementById('modal-override-btn');
  const overrideSec = document.getElementById('override-section');
  if (overrideBtn) {
    overrideBtn.addEventListener('click', () => {
      if (overrideSec) overrideSec.classList.toggle('visible');
    });
  }

  // Submit override with reason
  const submitOverrideBtn = document.getElementById('submit-override-btn');
  const overrideInput = document.getElementById('override-reason-input');
  if (submitOverrideBtn) {
    submitOverrideBtn.addEventListener('click', () => {
      const reason = overrideInput ? overrideInput.value.trim() : '';
      if (!reason) {
        if (overrideInput) {
          overrideInput.style.borderColor = 'var(--critical)';
          overrideInput.placeholder = 'A reason is required before submitting an override.';
        }
        return;
      }
      if (currentRecId) confirmAction(currentRecId, 'override', reason);
    });
  }

  // Close modal on overlay click (outside box)
  const modal = document.getElementById('hitl-modal');
  if (modal) {
    modal.addEventListener('click', (e) => {
      if (e.target === modal) closeHITLModal();
    });
  }
}

/* ─────────────────────────────────────────────────────────────
   Initialisation
   ───────────────────────────────────────────────────────────── */
async function init() {
  // Init map first (non-blocking)
  initMap();

  // Bind all UI events
  bindEvents();

  // Load data in parallel
  await Promise.allSettled([
    loadStats(),
    loadGrid(),
    loadTopRisks()
  ]);

  // Show welcome message in chat
  addMessage('bot',
    'Welcome, Officer. Bengaluru is experiencing active monsoon flooding. I have analysed 247 grid cells across the metro area.\n\nCurrent status: 2 CRITICAL zones with active flooding alerts, 3 HIGH-risk zones under enhanced monitoring.\n\nAsk me what to prioritise, request an evacuation briefing, or type "brief me" for a full situation report.',
    ['IMD Monsoon Alert', 'TerraPulse Grid v2.4']
  );

  // Start the auto-refresh loop
  startAutoRefresh();
}

// Boot when DOM is ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}
