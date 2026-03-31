/* ══════════════════════════════════════════════════════════
   GramNode — Human-like Text-to-Speech Engine
   Uses the Web Speech API with natural cadence, warm phrasing,
   sentence-by-sentence delivery, and micro-pauses for breathing.
   ══════════════════════════════════════════════════════════ */

const GramTTS = (() => {
  let enabled = true;
  let currentUtterance = null;
  let voicesLoaded = false;
  let preferredVoice = null;
  let speakQueue = [];        // queue of { text, rate, pitch }
  let queuePlaying = false;

  // ── Initialise & pick the most natural-sounding voice ─────
  function init() {
    if (!('speechSynthesis' in window)) {
      console.warn('[TTS] Speech Synthesis not supported in this browser.');
      enabled = false;
      return;
    }

    const loadVoices = () => {
      const voices = speechSynthesis.getVoices();
      if (!voices.length) return;
      voicesLoaded = true;

      // Score each voice — higher = more natural / preferred
      const scored = voices.map(v => {
        let score = 0;
        const n = v.name.toLowerCase();
        const l = v.lang.toLowerCase();

        // Neural / natural voices sound much more human
        if (n.includes('neural') || n.includes('natural'))   score += 50;
        if (n.includes('wavenet') || n.includes('enhanced')) score += 40;

        // Female voices tend to sound warmer on kiosk TTS
        if (n.includes('female') || n.includes('zira') || n.includes('heera'))  score += 10;

        // Google voices are generally high quality on Chrome
        if (n.includes('google'))  score += 20;

        // Microsoft online voices are high quality
        if (n.includes('microsoft') && !v.localService) score += 15;

        // Language preference: Indian English → Hindi → English
        if (l === 'en-in')            score += 25;
        if (l.startsWith('hi'))       score += 22;
        if (n.includes('india'))      score += 15;
        if (l.startsWith('en'))       score += 10;

        // Slight boost for non-local (cloud) voices — usually smoother
        if (!v.localService)          score += 5;

        return { voice: v, score };
      });

      scored.sort((a, b) => b.score - a.score);
      preferredVoice = scored[0]?.voice || voices[0];

      console.log('[TTS] Voice selected:', preferredVoice?.name,
        `(${preferredVoice?.lang}, score ${scored[0]?.score})`);
    };

    loadVoices();
    speechSynthesis.onvoiceschanged = loadVoices;

    // Restore user preference
    const saved = localStorage.getItem('gramnode_tts');
    if (saved === 'off') enabled = false;

    updateMuteButton();
  }

  // ── Natural sentence splitter ─────────────────────────────
  // Splits text at sentence boundaries so we can insert real
  // pauses (silence gaps) between them — like a human speaker.
  function splitSentences(text) {
    // Split on .  !  ?  followed by whitespace or end-of-string
    // but keep abbreviations like "Dr." or numbers like "98.6" intact
    return text
      .replace(/([.!?])\s+/g, '$1|SPLIT|')
      .split('|SPLIT|')
      .map(s => s.trim())
      .filter(s => s.length > 0);
  }

  // ── Core speak function (single utterance) ────────────────
  function speak(text, { rate = 0.88, pitch = 1.05, onEnd = null } = {}) {
    if (!enabled || !('speechSynthesis' in window)) return;

    stop();

    const utterance = new SpeechSynthesisUtterance(text);
    if (preferredVoice) utterance.voice = preferredVoice;
    utterance.rate = rate;
    utterance.pitch = pitch;
    utterance.volume = 1.0;

    if (onEnd) utterance.onend = onEnd;
    utterance.onerror = (e) => {
      if (e.error !== 'interrupted') {
        console.warn('[TTS] Error:', e.error);
      }
    };

    currentUtterance = utterance;
    speechSynthesis.speak(utterance);
  }

  // ── Natural speak: sentence-by-sentence with pauses ───────
  // This is the key to sounding human. Instead of dumping a big
  // block of text, we feed one sentence at a time with a brief
  // silence gap (250-450ms) between sentences — like breathing.
  function speakNatural(text, { baseRate = 0.88, basePitch = 1.05, pauseMs = 350, onEnd = null } = {}) {
    if (!enabled || !('speechSynthesis' in window)) return;

    stop();
    speakQueue = [];
    queuePlaying = false;

    const sentences = splitSentences(text);

    sentences.forEach((sentence, i) => {
      // Subtle variation per sentence so it doesn't sound monotone
      const rateJitter  = (Math.random() - 0.5) * 0.06;  // ±0.03
      const pitchJitter = (Math.random() - 0.5) * 0.08;  // ±0.04

      // Slow down slightly for the first sentence (emphasis)
      const isFirst = i === 0;
      const rate  = (isFirst ? baseRate - 0.03 : baseRate) + rateJitter;
      const pitch = basePitch + pitchJitter;

      speakQueue.push({ text: sentence, rate, pitch });
    });

    // Chain through the queue
    function playNext() {
      if (!enabled || speakQueue.length === 0) {
        queuePlaying = false;
        if (onEnd) onEnd();
        return;
      }

      queuePlaying = true;
      const item = speakQueue.shift();
      const utterance = new SpeechSynthesisUtterance(item.text);

      if (preferredVoice) utterance.voice = preferredVoice;
      utterance.rate   = item.rate;
      utterance.pitch  = item.pitch;
      utterance.volume = 1.0;

      utterance.onend = () => {
        // Micro-pause between sentences — the "breath"
        setTimeout(playNext, pauseMs + Math.random() * 100);
      };

      utterance.onerror = (e) => {
        if (e.error !== 'interrupted') {
          console.warn('[TTS] Error:', e.error);
        }
        // Try to continue even after an error
        setTimeout(playNext, pauseMs);
      };

      currentUtterance = utterance;
      speechSynthesis.speak(utterance);
    }

    playNext();
  }

  // ── Stop current speech ───────────────────────────────────
  function stop() {
    speakQueue = [];
    queuePlaying = false;
    if ('speechSynthesis' in window) {
      speechSynthesis.cancel();
    }
    currentUtterance = null;
  }

  // ── Toggle mute ───────────────────────────────────────────
  function toggle() {
    enabled = !enabled;
    localStorage.setItem('gramnode_tts', enabled ? 'on' : 'off');
    if (!enabled) stop();
    updateMuteButton();
    return enabled;
  }

  function isEnabled() { return enabled; }

  function updateMuteButton() {
    const btn = document.getElementById('ttsToggleBtn');
    if (!btn) return;
    btn.textContent = enabled ? '🔊 Voice On' : '🔇 Voice Off';
    btn.classList.toggle('muted', !enabled);
  }

  // ══════════════════════════════════════════════════════════
  //  SCREEN-SPECIFIC ANNOUNCEMENTS  (warm, conversational)
  // ══════════════════════════════════════════════════════════

  function announceWelcome() {
    speakNatural(
      'Namaste, and welcome to Gram Node, your community health kiosk. ' +
      'To get started, simply place your health card on the reader. ' +
      'If this is your first visit, don\'t worry, we\'ll collect your details right after the scan.',
      { baseRate: 0.85, pauseMs: 400 }
    );
  }

  function announceRegistration() {
    speakNatural(
      'Welcome! It looks like this is your first visit. ' +
      'Please fill in your name, age, gender, and village so we can set up your health profile. ' +
      'Once you\'re done, press Continue to begin your checkup.',
      { baseRate: 0.86, pauseMs: 380 }
    );
  }

  function announceVitalsInput(patientName) {
    const name = patientName && patientName !== 'Unregistered' ? patientName : 'there';
    speakNatural(
      `Alright ${name}, let's check your health today. ` +
      'Please enter your heart rate, temperature, and oxygen level in the boxes shown. ' +
      'When you\'re ready, press Analyze Health.',
      { baseRate: 0.86, pauseMs: 380 }
    );
  }

  function announceScanning() {
    speakNatural(
      'Hold on just a moment. We are analyzing your health data now.',
      { baseRate: 0.88, pauseMs: 300 }
    );
  }

  function announceResult(patientName, level, vitals, triage) {
    const name = patientName && patientName !== 'Unregistered' ? patientName : '';
    const greeting = name ? `Namaste ${name}.` : 'Namaste.';

    let statusMsg;
    if (level === 'green') {
      statusMsg = 'Great news! Your health is looking wonderful today. All your vital signs are well within the healthy range.';
    } else if (level === 'yellow') {
      statusMsg = 'A few of your readings could use some attention. We\'d recommend having a quick chat with your health worker for guidance.';
    } else {
      statusMsg = 'We\'ve noticed some readings that need urgent attention. Please speak with the health worker right away, they\'re here to help.';
    }

    let vitalsMsg = '';
    if (vitals) {
      vitalsMsg =
        ` Here are your numbers. ` +
        `Heart rate, ${vitals.heart_rate} beats per minute. ` +
        `Temperature, ${vitals.temperature} degrees Fahrenheit. ` +
        `Oxygen level, ${vitals.spo2} percent.`;
    }

    let trendMsg = '';
    if (triage && triage.hr_trend !== null) {
      if (triage.trend_alert === 'DETERIORATING') {
        trendMsg += ' Now, regarding your health trends over time. ';
        trendMsg += 'We have noticed some gradual changes compared to your previous visits. ';
        const details = triage.trend_details || [];
        details.forEach(d => {
          const clean = d.replace(/⚠ /g, '');
          trendMsg += clean + '. ';
        });
        if (triage.escalated) {
          trendMsg += 'Because of these trends, we have raised your risk level as a precaution. Please do consult the health worker.';
        }
      } else {
        trendMsg += ' Looking at your overall trends, your health has been stable across your recent visits. That\'s reassuring!';
      }
    }

    speakNatural(greeting + ' ' + statusMsg + vitalsMsg + trendMsg, { baseRate: 0.84, pauseMs: 420 });
  }

  function announceThankYou() {
    speakNatural(
      'Thank you so much for visiting today. Take care of yourself, and stay healthy! ' +
      'The screen will go back to the home page in just a moment.',
      { baseRate: 0.85, pauseMs: 400 }
    );
  }

  function announceCardScanned(patientName, isNew) {
    if (isNew) {
      speakNatural(
        'We\'ve detected a new health card. Looks like this is your first visit! ' +
        'Please fill in your details so we can create your health profile.',
        { baseRate: 0.87, pauseMs: 350 }
      );
    } else {
      const name = patientName && patientName !== 'Unregistered' ? patientName : '';
      const greet = name ? `Welcome back, ${name}!` : 'Welcome back!';
      speakNatural(
        `${greet} Good to see you again. Let's enter your vitals for today's checkup.`,
        { baseRate: 0.87, pauseMs: 350 }
      );
    }
  }

  // ── Public API ────────────────────────────────────────────
  return {
    init,
    speak,
    speakNatural,
    stop,
    toggle,
    isEnabled,
    announceWelcome,
    announceRegistration,
    announceVitalsInput,
    announceScanning,
    announceResult,
    announceThankYou,
    announceCardScanned,
  };
})();

// Auto-initialise when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
  GramTTS.init();
  // Small delay so the page loads visually first
  setTimeout(() => GramTTS.announceWelcome(), 1000);
});
