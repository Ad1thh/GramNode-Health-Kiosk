/* ══════════════════════════════════════════════════════════
   GramNode Kiosk Dashboard — Client Logic
   Socket.IO real-time updates + UI rendering
   ══════════════════════════════════════════════════════════ */

// ── State ─────────────────────────────────────────────────
let socket = null;
let allPatients = [];
let selectedPatientUid = null;

// ── Demo Scenarios ────────────────────────────────────────
const DEMO_SCENARIOS = [
  { label: '🟢 Lakshmi — Stable', desc: 'Normal vitals, no concerns',
    uid: 'A1B2C3D4', hr: 76, temp: 98.4, spo2: 97 },
  { label: '🟡 Rajesh — Worsening', desc: 'Gradual deterioration over visits',
    uid: 'E5F6A7B8', hr: 102, temp: 100.8, spo2: 92 },
  { label: '🔴 Anita — Critical', desc: 'High fever, tachycardia, low SpO2',
    uid: 'C9D0E1F2', hr: 125, temp: 103.2, spo2: 86 },
  { label: '🟢 Meena — First Follow-up', desc: 'Second visit, stable',
    uid: 'D3E4F5A6', hr: 70, temp: 97.9, spo2: 98 },
  { label: '🔴 Mohammad — Emergency', desc: 'Severe distress, needs referral',
    uid: 'B7C8D9E0', hr: 132, temp: 103.5, spo2: 83 },
  { label: '🆕 New Patient', desc: 'Unregistered UID, auto-registers',
    uid: 'FAFA0101', hr: 74, temp: 98.2, spo2: 98 },
];

// ── Initialization ────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initSocket();
  fetchStats();
  fetchPatients();
  renderSimPanel();
});

// ── Socket.IO ─────────────────────────────────────────────
function initSocket() {
  socket = io();

  socket.on('connect', () => {
    setConnectionStatus('online', 'Connected');
  });

  socket.on('disconnect', () => {
    setConnectionStatus('offline', 'Disconnected');
  });

  socket.on('status', (data) => {
    console.log('[WS]', data.message);
  });

  socket.on('new_scan', (data) => {
    handleNewScan(data);
  });
}

function setConnectionStatus(state, label) {
  const el = document.getElementById('connStatus');
  el.className = 'connection-indicator ' + state;
  el.querySelector('.label').textContent = label;
}

// ── API Calls ─────────────────────────────────────────────
async function fetchStats() {
  try {
    const res = await fetch('/api/stats');
    const stats = await res.json();
    updateStatsCards(stats);
  } catch (e) { console.error('Failed to fetch stats:', e); }
}

async function fetchPatients() {
  try {
    const res = await fetch('/api/patients');
    allPatients = await res.json();
    renderPatientTable(allPatients);
    document.getElementById('patientCount').textContent = allPatients.length + ' patients';
  } catch (e) { console.error('Failed to fetch patients:', e); }
}

async function fetchPatientHistory(uid) {
  try {
    const res = await fetch('/api/patient/' + uid);
    const data = await res.json();
    renderHistoryPanel(data.patient, data.history);
  } catch (e) { console.error('Failed to fetch history:', e); }
}

async function simulateScan(uid, hr, temp, spo2) {
  try {
    const res = await fetch('/api/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ uid, heart_rate: hr, temperature: temp, spo2: spo2 }),
    });
    const data = await res.json();
    handleNewScan(data);
  } catch (e) { console.error('Simulate failed:', e); }
}

// ── Core: Handle New Scan ─────────────────────────────────
function handleNewScan(data) {
  const { patient, vitals, triage, history } = data;

  // Update scan panel
  renderScanResult(patient, vitals, triage);

  // Update trend panel
  renderTrendPanel(triage);

  // Flash the scan panel border
  flashScanPanel(triage.risk_level);

  // Show alert overlay for RED
  if (triage.risk_level === 'RED') {
    showAlertOverlay(patient.name, triage.mews_score);
  }

  // Refresh stats & patients
  fetchStats();
  fetchPatients();

  // Select this patient & show history
  selectedPatientUid = patient.uid;
  renderHistoryPanel(patient, history);
}

// ── UI Renderers ──────────────────────────────────────────

function updateStatsCards(stats) {
  setText('statPatients', stats.total_patients, '.stat-value');
  setText('statVisits', stats.total_visits, '.stat-value');
  setText('statAlerts', stats.critical_alerts, '.stat-value');
  setText('statSync', stats.pending_sync, '.stat-value');
}

function setText(parentId, value, childSelector) {
  const el = document.getElementById(parentId);
  if (el) {
    const child = childSelector ? el.querySelector(childSelector) : el;
    if (child) child.textContent = value;
  }
}

function renderScanResult(patient, vitals, triage) {
  // Hide waiting, show result
  document.getElementById('scanWaiting').classList.add('hidden');
  const result = document.getElementById('scanResult');
  result.classList.remove('hidden');
  // Force re-animation
  result.style.animation = 'none';
  result.offsetHeight;
  result.style.animation = '';

  // Risk badge
  const badge = document.getElementById('riskBadge');
  badge.className = 'risk-badge ' + triage.risk_level.toLowerCase();
  document.getElementById('riskLevel').textContent =
    triage.risk_level === 'RED' ? '🔴 CRITICAL' :
    triage.risk_level === 'YELLOW' ? '🟡 OBSERVE' : '🟢 ROUTINE';
  document.getElementById('riskLabel').textContent =
    triage.risk_level === 'RED' ? 'Immediate Attention Required' :
    triage.risk_level === 'YELLOW' ? 'Monitor Closely' : 'All Vitals Normal';

  // Patient info
  document.getElementById('patientName').textContent = patient.name || 'Unregistered';
  document.getElementById('patientAge').textContent = patient.age ? 'Age: ' + patient.age : '';
  document.getElementById('patientGender').textContent = patient.gender ? (patient.gender === 'M' ? '♂ Male' : '♀ Female') : '';
  document.getElementById('patientVillage').textContent = patient.village || '';
  document.getElementById('patientUid').textContent = 'UID: ' + patient.uid;

  // Vitals
  document.getElementById('valHR').textContent = vitals.heart_rate;
  document.getElementById('valTemp').textContent = vitals.temperature;
  document.getElementById('valSpO2').textContent = vitals.spo2;
  document.getElementById('scoreHR').textContent = triage.hr_score;
  document.getElementById('scoreTemp').textContent = triage.temp_score;
  document.getElementById('scoreSpO2').textContent = triage.spo2_score;

  // Color the vital cards by score
  setVitalCardScore('vitalHR', triage.hr_score);
  setVitalCardScore('vitalTemp', triage.temp_score);
  setVitalCardScore('vitalSpO2', triage.spo2_score);

  // MEWS score
  const mewsEl = document.getElementById('mewsScore');
  mewsEl.textContent = triage.mews_score;
  mewsEl.style.color =
    triage.risk_level === 'RED' ? 'var(--red)' :
    triage.risk_level === 'YELLOW' ? 'var(--yellow)' : 'var(--green)';
}

function setVitalCardScore(id, score) {
  const el = document.getElementById(id);
  el.className = 'vital-card score-' + score;
}

function renderTrendPanel(triage) {
  const container = document.getElementById('trendItems');

  if (triage.hr_trend === null && triage.temp_trend === null && triage.spo2_trend === null) {
    container.innerHTML = '<p class="no-trend">No previous visits for trend comparison</p>';
    return;
  }

  let html = '';

  html += renderTrendItem('Heart Rate', triage.hr_trend, 'rising');
  html += renderTrendItem('Temperature', triage.temp_trend, 'rising');
  html += renderTrendItem('SpO2', triage.spo2_trend, 'falling');

  if (triage.trend_alert === 'DETERIORATING') {
    html += '<div class="trend-alert-badge">⚠ DETERIORATING TREND DETECTED</div>';
  }
  if (triage.escalated) {
    html += '<div class="trend-escalated-badge">↑ Risk escalated from GREEN due to trend</div>';
  }

  container.innerHTML = html;
}

function renderTrendItem(label, value, badDirection) {
  if (value === null || value === undefined) return '';
  const arrow = value > 1 ? '↑' : value < -1 ? '↓' : '→';
  let cls = 'stable';
  if (badDirection === 'rising' && value > 2) cls = 'rising';
  if (badDirection === 'falling' && value < -2) cls = 'falling';
  const sign = value > 0 ? '+' : '';
  return `<div class="trend-item">
    <span class="trend-label">${label}</span>
    <span class="trend-value ${cls}">${arrow} ${sign}${value.toFixed(1)}%</span>
  </div>`;
}

function flashScanPanel(level) {
  const panel = document.getElementById('scanPanel');
  panel.className = 'scan-panel risk-' + level.toLowerCase();
  // Remove class after 10s for next scan
  setTimeout(() => { panel.className = 'scan-panel'; }, 10000);
}

function renderPatientTable(patients) {
  const tbody = document.getElementById('patientTableBody');
  if (!patients.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty-row">No patients yet</td></tr>';
    return;
  }

  tbody.innerHTML = patients.map(p => {
    const risk = (p.risk_level || 'none').toLowerCase();
    const active = p.uid === selectedPatientUid ? ' active' : '';
    const lastVisit = p.last_visit ? timeAgo(p.last_visit) : '—';
    return `<tr class="${active}" onclick="selectPatient('${p.uid}')">
      <td>${p.name || 'Unregistered'}</td>
      <td>${p.age || '—'}</td>
      <td>${p.village || '—'}</td>
      <td>${p.visit_count || 0}</td>
      <td>${lastVisit}</td>
      <td><span class="risk-chip ${risk}">${(p.risk_level || '—').toUpperCase()}</span></td>
    </tr>`;
  }).join('');
}

function selectPatient(uid) {
  selectedPatientUid = uid;
  // Highlight row
  document.querySelectorAll('.patient-table tbody tr').forEach(tr => {
    tr.classList.toggle('active', tr.onclick.toString().includes(uid));
  });
  fetchPatientHistory(uid);
}

function renderHistoryPanel(patient, history) {
  const nameEl = document.getElementById('historyPatientName');
  nameEl.textContent = patient.name || patient.uid;

  const container = document.getElementById('historyContent');
  if (!history || !history.length) {
    container.innerHTML = '<p class="hint">No visit records yet</p>';
    return;
  }

  let html = '<table class="history-table"><thead><tr>';
  html += '<th>Date</th><th>HR</th><th>Temp</th><th>SpO2</th><th>MEWS</th><th>Risk</th>';
  html += '</tr></thead><tbody>';

  history.forEach(v => {
    const risk = v.risk_level.toLowerCase();
    const date = formatDate(v.created_at);
    html += `<tr>
      <td>${date}</td>
      <td>${v.heart_rate}</td>
      <td>${v.temperature}°F</td>
      <td>${v.spo2}%</td>
      <td>${v.mews_score}</td>
      <td><span class="risk-chip ${risk}">${v.risk_level}</span></td>
    </tr>`;
  });

  html += '</tbody></table>';

  // Sparklines
  if (history.length >= 2) {
    const reversed = [...history].reverse();
    html += '<div class="sparkline-container">';
    html += '<div class="sparkline-box"><canvas id="sparkHR" height="50"></canvas><div class="label">Heart Rate</div></div>';
    html += '<div class="sparkline-box"><canvas id="sparkTemp" height="50"></canvas><div class="label">Temperature</div></div>';
    html += '<div class="sparkline-box"><canvas id="sparkSpO2" height="50"></canvas><div class="label">SpO2</div></div>';
    html += '</div>';
    container.innerHTML = html;

    // Draw sparklines after DOM update
    requestAnimationFrame(() => {
      drawSparkline('sparkHR', reversed.map(v => v.heart_rate), '#22d3ee');
      drawSparkline('sparkTemp', reversed.map(v => v.temperature), '#f59e0b');
      drawSparkline('sparkSpO2', reversed.map(v => v.spo2), '#10b981');
    });
  } else {
    container.innerHTML = html;
  }
}

// ── Sparkline Renderer ────────────────────────────────────
function drawSparkline(canvasId, data, color) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !data.length) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width = canvas.offsetWidth * 2;
  const H = canvas.height = 100;
  ctx.clearRect(0, 0, W, H);

  const pad = 10;
  const min = Math.min(...data) - 1;
  const max = Math.max(...data) + 1;
  const range = max - min || 1;
  const stepX = (W - pad * 2) / Math.max(data.length - 1, 1);

  // Gradient fill
  const grad = ctx.createLinearGradient(0, 0, 0, H);
  grad.addColorStop(0, color + '40');
  grad.addColorStop(1, color + '00');

  ctx.beginPath();
  ctx.moveTo(pad, H - pad);
  data.forEach((v, i) => {
    const x = pad + i * stepX;
    const y = H - pad - ((v - min) / range) * (H - pad * 2);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });

  // Fill area
  const lastX = pad + (data.length - 1) * stepX;
  ctx.lineTo(lastX, H - pad);
  ctx.lineTo(pad, H - pad);
  ctx.fillStyle = grad;
  ctx.fill();

  // Stroke line
  ctx.beginPath();
  data.forEach((v, i) => {
    const x = pad + i * stepX;
    const y = H - pad - ((v - min) / range) * (H - pad * 2);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = color;
  ctx.lineWidth = 2.5;
  ctx.lineJoin = 'round';
  ctx.stroke();

  // Dots
  data.forEach((v, i) => {
    const x = pad + i * stepX;
    const y = H - pad - ((v - min) / range) * (H - pad * 2);
    ctx.beginPath();
    ctx.arc(x, y, 3.5, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  });
}

// ── Alert Overlay ─────────────────────────────────────────
function showAlertOverlay(name, mews) {
  const overlay = document.getElementById('alertOverlay');
  document.getElementById('alertMessage').textContent =
    `${name} — MEWS Score: ${mews}. Immediate medical attention required.`;
  overlay.classList.remove('hidden');

  // Play alert sound (Web Audio API beep)
  playAlertBeep();
}

function dismissAlert() {
  document.getElementById('alertOverlay').classList.add('hidden');
}

function playAlertBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.25, 0.5].forEach(delay => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.frequency.value = 880;
      osc.type = 'square';
      gain.gain.setValueAtTime(0.15, ctx.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + delay + 0.2);
      osc.start(ctx.currentTime + delay);
      osc.stop(ctx.currentTime + delay + 0.2);
    });
  } catch (e) { /* Audio not available */ }
}

// ── Simulate Panel ────────────────────────────────────────
function toggleSimPanel() {
  document.getElementById('simPanel').classList.toggle('hidden');
}

function renderSimPanel() {
  const container = document.getElementById('simScenarios');
  container.innerHTML = DEMO_SCENARIOS.map((s, i) =>
    `<button class="sim-btn" onclick="runScenario(${i})">
      <div>
        <div class="sim-name">${s.label}</div>
        <div class="sim-desc">${s.desc}</div>
      </div>
    </button>`
  ).join('');
}

function runScenario(index) {
  const s = DEMO_SCENARIOS[index];
  simulateScan(s.uid, s.hr, s.temp, s.spo2);
  document.getElementById('simPanel').classList.add('hidden');
}

function runCustomSim() {
  const uid = document.getElementById('simUid').value || 'CUSTOM01';
  const hr = parseFloat(document.getElementById('simHR').value) || 78;
  const temp = parseFloat(document.getElementById('simTemp').value) || 98.6;
  const spo2 = parseFloat(document.getElementById('simSpO2').value) || 97;
  simulateScan(uid, hr, temp, spo2);
  document.getElementById('simPanel').classList.add('hidden');
}

// ── Utilities ─────────────────────────────────────────────
function timeAgo(isoStr) {
  const diff = Date.now() - new Date(isoStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'Just now';
  if (mins < 60) return mins + 'm ago';
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return hrs + 'h ago';
  const days = Math.floor(hrs / 24);
  return days + 'd ago';
}

function formatDate(isoStr) {
  const d = new Date(isoStr);
  const day = d.getDate().toString().padStart(2, '0');
  const mon = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getMonth()];
  const hr = d.getHours().toString().padStart(2, '0');
  const min = d.getMinutes().toString().padStart(2, '0');
  return `${day} ${mon} ${hr}:${min}`;
}
