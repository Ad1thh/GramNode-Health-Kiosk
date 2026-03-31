/* ══════════════════════════════════════════════════════════
   GramNode Patient Kiosk — Client Logic v2.0
   Flow: IDLE → (RFID Scan) → REGISTER (if new) → SCANNING → RESULT → THANKYOU
   Sensor mode: RFID scan with simulated vitals skips manual input.
   ══════════════════════════════════════════════════════════ */

let socket = null;
let currentUid = null;
let currentPatient = null;
let returnTimer = null;
let pendingVitals = null;
let currentVitals = null;
let currentTriage = null;
let symptomQuestions = [];
let symptomAnswers = {};
let currentQuestionIdx = 0;  // Holds vitals from sensor scan while registering new patient

// ── State Machine ─────────────────────────────────────────
function showScreen(id) {
  document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
  const el = document.getElementById(id);
  if (el) { el.classList.add('active'); el.style.animation = 'none'; el.offsetHeight; el.style.animation = ''; }
  if (returnTimer) { clearTimeout(returnTimer); returnTimer = null; }
  // Stop any in-progress speech before new screen announcement
  if (typeof GramTTS !== 'undefined') GramTTS.stop();
}

// ── Socket.IO ─────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  socket = io();
  socket.on('connect', () => console.log('[Kiosk] Connected'));

  // UID-only scan (manual mode fallback)
  socket.on('uid_scanned', handleUidScanned);

  // Full scan results (sensor mode — vitals included)
  socket.on('new_scan', handleNewScan);
});

// ── IDLE Screen ───────────────────────────────────────────
function goToIdle() {
  currentUid = null;
  currentPatient = null;
  showScreen('screen-idle');
  GramTTS.announceWelcome();
}

// ── Handle RFID UID Scan (manual mode — no vitals) ────────
function handleUidScanned(data) {
  currentUid = data.uid;
  currentPatient = data.patient;

  GramTTS.announceCardScanned(data.patient.name, data.is_new);

  if (data.is_new) {
    // New card → collect patient details first
    goToRegister(data.uid);
  } else {
    // Known patient → go straight to vitals input
    goToVitalsInput(data.patient);
  }
}

// ── Handle Full Scan (sensor mode — vitals included) ──────
function handleNewScan(data) {
  const { patient, vitals, triage, history } = data;
  if (!vitals || !triage) return; // Safety check

  currentPatient = patient;
  currentUid = patient.uid || patient.uid;

  // Show "reading sensors" animation briefly, then display result
  showScreen('screen-scanning');
  document.getElementById('scanMsg').textContent = 'Reading sensor data...';

  // Brief animation delay for a professional feel
  setTimeout(() => {
    document.getElementById('scanMsg').textContent = 'Analyzing vitals...';
    setTimeout(() => displayResult(data), 800);
  }, 1200);
}

// ── Registration / Detail Collection ──────────────────────
function goToRegister(uid) {
  if (uid) {
    currentUid = uid;
  } else if (!currentUid) {
    // Fallback: generate a random UID (shouldn't happen normally)
    const chars = '0123456789ABCDEF';
    let u = '';
    for (let i = 0; i < 8; i++) u += chars[Math.floor(Math.random() * 16)];
    currentUid = u;
  }

  document.getElementById('regUidDisplay').textContent = currentUid;
  document.getElementById('regName').value = '';
  document.getElementById('regAge').value = '';
  document.getElementById('regGender').value = '';
  document.getElementById('regVillage').value = '';
  showScreen('screen-register');
  GramTTS.announceRegistration();
}

async function submitRegistration() {
  const name = document.getElementById('regName').value.trim();
  const age = document.getElementById('regAge').value;
  const gender = document.getElementById('regGender').value;
  const village = document.getElementById('regVillage').value.trim();

  if (!name) { alert('Please enter the patient\'s name.'); return; }

  try {
    // Register the patient with the scanned UID
    await fetch('/api/patient/' + currentUid + '/update', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, age: parseInt(age) || null, gender, village }),
    });

    // Fetch updated patient data
    const res = await fetch('/api/patient/' + currentUid);
    const data = await res.json();
    currentPatient = data.patient;

    // If sensor vitals are pending, auto-process them
    if (pendingVitals) {
      showScreen('screen-scanning');
      document.getElementById('scanMsg').textContent = 'Processing sensor data...';
      GramTTS.announceScanning();

      const vitalsRes = await fetch('/api/process_vitals', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          uid: currentUid,
          heart_rate: pendingVitals.heart_rate,
          temperature: pendingVitals.temperature,
          spo2: pendingVitals.spo2,
        }),
      });
      const result = await vitalsRes.json();
      pendingVitals = null;
      setTimeout(() => displayResult(result), 1500);
    } else {
      // No pending vitals — go to manual input
      goToVitalsInput(currentPatient);
    }
  } catch (e) {
    console.error('Registration failed:', e);
    alert('Registration failed. Please try again.');
  }
}

// ── Vitals Input Screen (manual fallback) ─────────────────
function goToVitalsInput(patient) {
  currentPatient = patient;
  const name = patient.name !== 'Unregistered' ? patient.name : 'Patient';
  document.getElementById('vitalsPatientName').textContent = name;
  document.getElementById('vitalsUid').textContent = patient.uid || currentUid;

  // Clear previous values
  document.getElementById('inputHR').value = '';
  document.getElementById('inputTemp').value = '';
  document.getElementById('inputSpO2').value = '';

  showScreen('screen-vitals');
  GramTTS.announceVitalsInput(patient.name);
}

async function submitVitals() {
  const hr = parseFloat(document.getElementById('inputHR').value);
  const temp = parseFloat(document.getElementById('inputTemp').value);
  const spo2 = parseFloat(document.getElementById('inputSpO2').value);

  if (isNaN(hr) || isNaN(temp) || isNaN(spo2)) {
    alert('Please enter all vital signs.'); return;
  }
  if (hr < 30 || hr > 200) { alert('Heart rate should be between 30-200 bpm.'); return; }
  if (temp < 90 || temp > 110) { alert('Temperature should be between 90-110 °F.'); return; }
  if (spo2 < 50 || spo2 > 100) { alert('SpO2 should be between 50-100%.'); return; }

  // Show processing animation
  showScreen('screen-scanning');
  document.getElementById('scanMsg').textContent = 'Processing health data...';
  GramTTS.announceScanning();

  try {
    const res = await fetch('/api/process_vitals', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        uid: currentUid,
        heart_rate: hr,
        temperature: temp,
        spo2: spo2,
      }),
    });
    const data = await res.json();
    // Brief delay for UX (show processing animation)
    setTimeout(() => displayResult(data), 1200);
  } catch (e) {
    console.error('Processing failed:', e);
    alert('Failed to process vitals. Please try again.');
    goToVitalsInput(currentPatient);
  }
}

// ── Display Result ────────────────────────────────────────
function displayResult(data) {
  const { patient, vitals, triage, history } = data;
  if (!vitals || !triage) return;

  currentPatient = patient;
  const level = triage.risk_level.toLowerCase();
  const name = patient.name !== 'Unregistered' ? patient.name : 'Patient';

  // Emoji & greeting
  document.getElementById('resultEmoji').textContent =
    level === 'green' ? '😊' : level === 'yellow' ? '🤔' : '🚨';
  document.getElementById('resultGreeting').textContent = 'Namaste, ' + name + '!';

  // Status text
  const statusEl = document.getElementById('resultStatusText');
  statusEl.className = 'result-status ' + level;
  statusEl.textContent =
    level === 'green' ? '✓ Your health looks great today!' :
    level === 'yellow' ? '⚠ Some readings need attention' :
    '⚠ Please see the health worker immediately';

  // Vitals
  setVital('resHR', '❤️', vitals.heart_rate, 'bpm', 'Heart Rate', triage.hr_score);
  setVital('resTemp', '🌡️', vitals.temperature, '°F', 'Temperature', triage.temp_score);
  setVital('resSpO2', '🫁', vitals.spo2, '%', 'Oxygen Level', triage.spo2_score);

  // Message
  const msgEl = document.getElementById('resultMessage');
  msgEl.className = 'result-message ' + level;
  msgEl.textContent =
    level === 'green' ? 'All your vital signs are within normal range. Keep up the good health! 💪' :
    level === 'yellow' ? 'Some of your readings are slightly outside the normal range. The health worker will review your results.' :
    'Your readings indicate a concern. Please consult the health worker at the centre right away.';

  // Layer 2: Early Detection — Trend Analysis
  const trendEl = document.getElementById('resultTrend');
  const alertEl = document.getElementById('earlyDetectAlert');
  const escalEl = document.getElementById('escalationNotice');
  const detailsEl = document.getElementById('trendDetails');

  if (triage.hr_trend !== null) {
    // Show trend comparison
    trendEl.classList.remove('hidden');
    document.getElementById('trendHR').innerHTML = formatTrend(triage.hr_trend, 'rising');
    document.getElementById('trendTemp').innerHTML = formatTrend(triage.temp_trend, 'rising');
    document.getElementById('trendSpO2').innerHTML = formatTrend(triage.spo2_trend, 'falling');

    // Show early detection alert if trend is deteriorating
    if (triage.trend_alert === 'DETERIORATING') {
      alertEl.classList.remove('hidden');
      const details = triage.trend_details || [];
      document.getElementById('earlyDetectMsg').textContent =
        'Trend analysis detected gradual changes: ' + details.join('; ').replace(/⚠ /g, '');

      // Show individual trend detail lines
      if (details.length) {
        detailsEl.classList.remove('hidden');
        detailsEl.innerHTML = details.map(d => `<div class="trend-detail-item">${d}</div>`).join('');
      }
    } else {
      alertEl.classList.add('hidden');
      detailsEl.classList.add('hidden');
    }

    // Show escalation notice if risk was bumped up by Layer 2
    if (triage.escalated) {
      escalEl.classList.remove('hidden');
    } else {
      escalEl.classList.add('hidden');
    }
  } else {
    trendEl.classList.add('hidden');
    alertEl.classList.add('hidden');
    escalEl.classList.add('hidden');
    detailsEl.classList.add('hidden');
  }

  window._patientHistory = history;
  window._patientName = name;
  currentVitals = vitals;
  currentTriage = triage;

  // Show symptom check button for YELLOW/RED risk
  const btnSymptoms = document.getElementById('btnSymptoms');
  if (level === 'yellow' || level === 'red') {
    btnSymptoms.classList.remove('hidden');
  } else {
    btnSymptoms.classList.add('hidden');
  }

  showScreen('screen-result');
  GramTTS.announceResult(name, level, vitals, triage);
}

function setVital(id, icon, value, unit, label, score) {
  const el = document.getElementById(id);
  el.className = 'result-vital ' + (score === 0 ? 'ok' : score <= 1 ? 'warn' : 'danger');
  el.querySelector('.icon').textContent = icon;
  el.querySelector('.value').textContent = value;
  el.querySelector('.unit').textContent = unit;
  el.querySelector('.label').textContent = label;
}

function formatTrend(val, badDir) {
  if (val === null) return '—';
  const sign = val > 0 ? '+' : '';
  let cls = 'ok';
  if (badDir === 'rising' && val > 2) cls = 'up';
  if (badDir === 'falling' && val < -2) cls = 'down';
  return `<span class="val ${cls}">${sign}${val.toFixed(1)}%</span>`;
}

// ── Done / Thank You ──────────────────────────────────────
function finishCheckup() {
  showScreen('screen-thankyou');
  GramTTS.announceThankYou();
  returnTimer = setTimeout(() => goToIdle(), 8000);
}

// ══════════════════════════════════════════════════════════
//  SYMPTOM QUESTIONNAIRE + DISEASE PREDICTION
// ══════════════════════════════════════════════════════════

async function startSymptomCheck() {
  if (!currentVitals) return;

  // Fetch relevant questions from backend
  try {
    const res = await fetch('/api/symptom_questions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(currentVitals),
    });
    const data = await res.json();
    symptomQuestions = data.questions || [];
    symptomAnswers = {};
    currentQuestionIdx = 0;

    if (!symptomQuestions.length) {
      alert('No additional questions needed.'); return;
    }

    showScreen('screen-symptoms');
    renderQuestion();
    GramTTS.speak('Please answer a few health questions. Tap Yes or No for each question.', { rate: 0.85 });
  } catch (e) {
    console.error('Failed to load questions:', e);
  }
}

function renderQuestion() {
  const q = symptomQuestions[currentQuestionIdx];
  const total = symptomQuestions.length;
  const num = currentQuestionIdx + 1;

  // Update progress bar
  const pct = (num / total) * 100;
  document.getElementById('symptomProgressBar').style.width = pct + '%';

  // Render the current question
  const area = document.getElementById('symptomQuestionArea');
  area.innerHTML = `
    <div class="symptom-question" style="animation: fadeSlideIn 0.4s ease-out">
      <div class="sq-number">Question ${num} of ${total}</div>
      <div class="sq-icon">${q.icon}</div>
      <div class="sq-text">${q.text}</div>
      <div class="sq-buttons">
        <button class="sq-btn sq-yes ${symptomAnswers[q.id] === true ? 'selected' : ''}" onclick="answerSymptom('${q.id}', true)">
          ✓ Yes
        </button>
        <button class="sq-btn sq-no ${symptomAnswers[q.id] === false ? 'selected' : ''}" onclick="answerSymptom('${q.id}', false)">
          ✗ No
        </button>
      </div>
    </div>
  `;

  // Update next button text
  const btnNext = document.getElementById('btnNextQ');
  btnNext.textContent = (num === total) ? 'Get Results →' : 'Next →';

  // TTS read the question
  GramTTS.speak(q.text, { rate: 0.9 });
}

function answerSymptom(id, value) {
  symptomAnswers[id] = value;
  // Re-render to show selection
  renderQuestion();
}

async function nextQuestion() {
  const q = symptomQuestions[currentQuestionIdx];

  // Ensure current question is answered
  if (symptomAnswers[q.id] === undefined) {
    GramTTS.speak('Please tap Yes or No to answer the question.', { rate: 0.9 });
    return;
  }

  if (currentQuestionIdx < symptomQuestions.length - 1) {
    // Next question
    currentQuestionIdx++;
    renderQuestion();
  } else {
    // All answered — submit for prediction
    await submitSymptoms();
  }
}

function skipSymptoms() {
  finishCheckup();
}

async function submitSymptoms() {
  showScreen('screen-scanning');
  document.getElementById('scanMsg').textContent = 'Analyzing symptoms...';
  GramTTS.speak('Analyzing your symptoms. Please wait.', { rate: 0.9 });

  try {
    const res = await fetch('/api/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        heart_rate: currentVitals.heart_rate,
        temperature: currentVitals.temperature,
        spo2: currentVitals.spo2,
        symptoms: symptomAnswers,
      }),
    });
    const data = await res.json();
    setTimeout(() => displayPredictions(data.predictions || []), 1500);
  } catch (e) {
    console.error('Prediction failed:', e);
    finishCheckup();
  }
}

function displayPredictions(predictions) {
  const listEl = document.getElementById('predictionList');

  if (!predictions.length) {
    listEl.innerHTML = `
      <div class="prediction-card">
        <div class="pred-header">
          <span class="pred-icon">✓</span>
          <div><h4>No specific condition detected</h4></div>
        </div>
        <p class="pred-desc">Your symptoms don't strongly match any common condition. Please consult the health worker for further evaluation.</p>
      </div>
    `;
    showScreen('screen-prediction');
    GramTTS.speak('No specific condition was detected. Please consult the health worker for further evaluation.', { rate: 0.85 });
    return;
  }

  let html = '';
  let speechText = 'Health analysis complete. ';

  predictions.forEach((p, i) => {
    const severityClass = p.severity === 'high' ? 'severity-high' : 'severity-moderate';
    const rank = i === 0 ? 'Most likely: ' : '';

    html += `
      <div class="prediction-card ${i === 0 ? 'primary' : ''}" style="animation: fadeSlideIn ${0.3 + i * 0.15}s ease-out">
        <div class="pred-header">
          <span class="pred-confidence">${p.confidence}%</span>
          <div>
            <h4>${p.name}</h4>
            <span class="pred-severity ${severityClass}">${p.severity === 'high' ? '⚠ High Priority' : 'Moderate'}</span>
          </div>
        </div>
        <p class="pred-desc">${p.description}</p>
        <div class="pred-advice">
          <strong>💊 Advice:</strong> ${p.advice}
        </div>
      </div>
    `;

    speechText += `${rank}${p.name}, with ${p.confidence} percent confidence. ${p.advice} `;
  });

  speechText += 'Please note, this is a screening tool. Consult the health worker for proper diagnosis.';

  listEl.innerHTML = html;
  showScreen('screen-prediction');
  GramTTS.speak(speechText, { rate: 0.85 });
}

// ── History Modal ─────────────────────────────────────────
function showHistory() {
  const history = window._patientHistory || [];
  const name = window._patientName || 'Patient';

  let html = `<h3>📋 Visit History — ${name}</h3>`;
  if (!history.length) {
    html += '<p>No previous visits recorded.</p>';
  } else {
    html += '<table><thead><tr><th>Date</th><th>HR</th><th>Temp</th><th>SpO2</th><th>Status</th></tr></thead><tbody>';
    history.forEach(v => {
      const d = new Date(v.created_at);
      const date = d.getDate() + ' ' + ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getMonth()];
      const r = v.risk_level.toLowerCase();
      const label = r === 'green' ? 'Normal' : r === 'yellow' ? 'Observe' : 'Critical';
      html += `<tr><td>${date}</td><td>${v.heart_rate} bpm</td><td>${v.temperature}°F</td><td>${v.spo2}%</td><td><span class="chip ${r}">${label}</span></td></tr>`;
    });
    html += '</tbody></table>';
  }
  html += '<button class="btn-close-modal" onclick="closeHistory()">Close</button>';

  const overlay = document.createElement('div');
  overlay.className = 'history-overlay';
  overlay.id = 'historyOverlay';
  overlay.innerHTML = `<div class="history-modal">${html}</div>`;
  document.body.appendChild(overlay);
}

function closeHistory() {
  const el = document.getElementById('historyOverlay');
  if (el) el.remove();
}

// ── Simulate RFID Scan (without hardware) ─────────────────
async function simulateRfidScan() {
  const uid = document.getElementById('simUidInput').value.trim();
  if (!uid) { alert('Please enter a UID to simulate.'); return; }

  showScreen('screen-scanning');
  document.getElementById('scanMsg').textContent = 'Scanning RFID card...';

  try {
    const res = await fetch('/api/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ uid, mode: 'manual' }),
    });
    const data = await res.json();
    setTimeout(() => handleUidScanned(data), 1000);
  } catch (e) {
    console.error('Simulate failed:', e);
    goToIdle();
  }
}
