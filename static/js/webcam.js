/* Webcam detection logic — null-safe, works on both webcam and exam pages */
let stream = null;
let detecting = false;
let sessionStart = null;
let sessionTimer = null;
let stats = { total: 0, phone: 0, book: 0, person: 0 };

// Helper: get element or null safely
const $el = id => document.getElementById(id);

// Session timer
function startSessionTimer() {
  sessionStart = Date.now();
  sessionTimer = setInterval(() => {
    const elapsed = Math.floor((Date.now() - sessionStart) / 1000);
    const h = String(Math.floor(elapsed / 3600)).padStart(2, '0');
    const m = String(Math.floor((elapsed % 3600) / 60)).padStart(2, '0');
    const s = String(elapsed % 60).padStart(2, '0');
    const el = $el('session-timer');
    if (el) el.innerHTML = `<i class="fas fa-clock"></i> ${h}:${m}:${s}`;
  }, 1000);
}

// Alert sound using Web Audio API fallback
function playAlertSound() {
  try {
    const el = $el('alert-sound');
    if (el) { el.currentTime = 0; el.play().catch(() => {}); }
  } catch (e) {}
  try {
    const ac = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ac.createOscillator();
    const gain = ac.createGain();
    osc.connect(gain); gain.connect(ac.destination);
    osc.type = 'square';
    osc.frequency.setValueAtTime(880, ac.currentTime);
    osc.frequency.setValueAtTime(550, ac.currentTime + 0.15);
    osc.frequency.setValueAtTime(880, ac.currentTime + 0.3);
    gain.gain.setValueAtTime(0.35, ac.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + 0.5);
    osc.start(); osc.stop(ac.currentTime + 0.5);
  } catch (e) {}
}

async function startDetection() {
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 640, height: 480, facingMode: 'user' }, audio: false
    });
    const video = $el('webcam-video');
    if (!video) { console.error('No #webcam-video element'); return; }

    video.srcObject = stream;
    video.style.display = 'block';

    // Hide overlay — accept multiple possible IDs
    ['video-overlay', 'cam-overlay'].forEach(id => {
      const el = $el(id);
      if (el) el.style.display = 'none';
    });

    const canvas = $el('detection-canvas');
    if (canvas) canvas.style.display = 'block';

    const startBtn = $el('start-btn'); if (startBtn) startBtn.classList.add('hidden');
    const stopBtn  = $el('stop-btn');  if (stopBtn)  stopBtn.classList.remove('hidden');

    detecting = true;
    startSessionTimer();

    // FPS tracking
    let frames = 0, lastFPSTime = Date.now();
    const fpsTimer = setInterval(() => {
      if (!detecting) { clearInterval(fpsTimer); return; }
      const fps = Math.round(frames / ((Date.now() - lastFPSTime) / 1000));
      const el = $el('fps-counter') || $el('fps-val');
      if (el) el.textContent = `${fps}`;
      frames = 0; lastFPSTime = Date.now();
    }, 1000);

    let lastDetect = 0;
    const DETECT_INTERVAL = 700; // detect every 700ms for responsiveness

    function detectLoop() {
      if (!detecting) return;
      const now = Date.now();
      if (now - lastDetect >= DETECT_INTERVAL) {
        lastDetect = now;
        captureAndDetect();
        frames++;
      }
      if (video.requestVideoFrameCallback) {
        video.requestVideoFrameCallback(detectLoop);
      } else {
        setTimeout(detectLoop, 33);
      }
    }

    video.onloadedmetadata = () => {
      if (canvas) { canvas.width = video.videoWidth; canvas.height = video.videoHeight; }
      if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(detectLoop);
      else detectLoop();
    };

    fetch('/api/detection_status').then(r => r.json()).then(d => {
      const el = $el('model-status') || $el('model-lbl');
      if (el) el.textContent = d.model_type || '';
    }).catch(() => {});

  } catch (err) {
    alert('Cannot access webcam: ' + err.message + '\n\nPlease allow camera permission and refresh.');
  }
}

async function captureAndDetect() {
  const video = $el('webcam-video');
  if (!video || !video.videoWidth || !video.videoHeight) return;

  const offCanvas = document.createElement('canvas');
  offCanvas.width = video.videoWidth;
  offCanvas.height = video.videoHeight;
  offCanvas.getContext('2d').drawImage(video, 0, 0);
  const imageData = offCanvas.toDataURL('image/jpeg', 0.75);

  try {
    const res = await fetch('/detect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image: imageData })
    });
    if (!res.ok) return;
    const data = await res.json();
    handleDetectionResult(data);
  } catch (e) {
    console.warn('Detection request failed:', e);
  }
}

function handleDetectionResult(data) {
  const { detections, alert: hasAlert, annotated_image } = data;

  // Draw annotated frame on canvas overlay
  const canvas = $el('detection-canvas');
  if (annotated_image && canvas) {
    const ctx = canvas.getContext('2d');
    const img = new Image();
    img.onload = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    };
    img.src = 'data:image/jpeg;base64,' + annotated_image;
  }

  // Update detection count
  const dc = $el('detection-count');
  if (dc) dc.textContent = `Detections: ${detections.length}`;

  if (hasAlert && detections.length > 0) {
    showAlert(detections);
    stats.total++;
    const tot = $el('total-detections') || $el('total-det');
    if (tot) tot.textContent = stats.total;
    detections.forEach(det => {
      addAlertToFeed(det);
      updateStats(det);
      addLogEntry(det);
      updateRules(det);
    });
  } else {
    hideAlert();
    // Still update stats for non-alert detections (persons etc)
    detections.forEach(det => {
      addLogEntry(det);
      updateStats(det);
    });
  }
}

let alertTimeout = null;

function showAlert(detections) {
  playAlertSound();
  // Support both webcam-page overlay and exam-page cam-alert
  const overlay = $el('alert-overlay');
  if (overlay) {
    const label = detections.map(d => d.label).join(', ');
    const txt = overlay.querySelector('.alert-text');
    if (txt) txt.textContent = `⚠ ${label.toUpperCase()} DETECTED`;
    overlay.classList.remove('hidden');
  }
  const camAlert = $el('cam-alert');
  if (camAlert) {
    camAlert.textContent = '⚠ ' + detections.map(d => d.label.toUpperCase()).join(' | ');
    camAlert.style.display = 'block';
  }
  clearTimeout(alertTimeout);
  alertTimeout = setTimeout(hideAlert, 3500);
}

function hideAlert() {
  const overlay = $el('alert-overlay');
  if (overlay) overlay.classList.add('hidden');
  const camAlert = $el('cam-alert');
  if (camAlert) camAlert.style.display = 'none';
}

function addAlertToFeed(det) {
  const feed = $el('alerts-feed');
  if (!feed) return;
  const noAlerts = feed.querySelector('.no-alerts');
  if (noAlerts) noAlerts.remove();
  const item = document.createElement('div');
  item.className = 'alert-item';
  item.innerHTML = `
    <i class="fas fa-exclamation-triangle"></i>
    <span class="alert-label">${det.label}</span>
    <span class="alert-time">${new Date().toLocaleTimeString()}</span>
  `;
  feed.insertBefore(item, feed.firstChild);
  while (feed.children.length > 8) feed.removeChild(feed.lastChild);
}

function updateStats(det) {
  const label = det.label.toLowerCase();
  if (label.includes('phone') || label.includes('mobile') || label.includes('cell')) {
    stats.phone++;
    const el = $el('phone-count') || $el('phone-cnt');
    if (el) el.textContent = stats.phone;
  } else if (label.includes('book') || label.includes('paper') || label.includes('notebook')) {
    stats.book++;
    const el = $el('book-count');
    if (el) el.textContent = stats.book;
  } else if (label.includes('person') || label.includes('multiple')) {
    stats.person++;
    const el = $el('person-count') || $el('person-cnt');
    if (el) el.textContent = stats.person;
  }
}

function updateRules(det) {
  const label = det.label.toLowerCase();
  if (label.includes('phone') || label.includes('mobile') || label.includes('cell')) {
    markRuleFail('rule-phone'); markRuleFail('r-phone');
  }
  if (label.includes('person') || label.includes('multiple')) {
    markRuleFail('rule-person'); markRuleFail('r-person');
  }
  if (label.includes('book') || label.includes('paper')) {
    markRuleFail('r-book');
  }
}

function markRuleFail(id) {
  const el = $el(id);
  if (!el) return;
  el.className = (el.className || '') + ' fail rule-warn';
  const icon = el.querySelector('i');
  if (icon) icon.className = 'fas fa-times-circle';
}

function addLogEntry(det) {
  const log = $el('detection-log');
  if (!log) return;
  const empty = log.querySelector('.log-empty');
  if (empty) empty.remove();
  const entry = document.createElement('div');
  entry.className = 'log-entry';
  entry.innerHTML = `
    <span>${det.label}</span>
    <span>${(det.confidence * 100).toFixed(0)}%</span>
    <span>${new Date().toLocaleTimeString()}</span>
  `;
  log.insertBefore(entry, log.firstChild);
  while (log.children.length > 12) log.removeChild(log.lastChild);
}

function stopDetection() {
  detecting = false;
  if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
  if (sessionTimer) clearInterval(sessionTimer);

  const video   = $el('webcam-video');
  const canvas  = $el('detection-canvas');
  const startBtn = $el('start-btn');
  const stopBtn  = $el('stop-btn');

  if (video)  video.style.display = 'none';
  if (canvas) canvas.style.display = 'none';

  // Restore overlay — support multiple ID names
  ['video-overlay', 'cam-overlay'].forEach(id => {
    const el = $el(id);
    if (el) el.style.display = 'flex';
  });

  if (startBtn) startBtn.classList.remove('hidden');
  if (stopBtn)  stopBtn.classList.add('hidden');
  hideAlert();
  fetch('/stop_webcam', { method: 'POST' }).catch(() => {});
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
}

// Tab switch detection
document.addEventListener('visibilitychange', () => {
  if (document.hidden && detecting) {
    markRuleFail('rule-tab'); markRuleFail('r-tab');
    const warn = $el('tab-warning');
    if (warn) { warn.classList.remove('hidden'); setTimeout(() => warn.classList.add('hidden'), 5000); }
  }
});

// Fullscreen change
document.addEventListener('fullscreenchange', () => {
  const warn = $el('fullscreen-warning');
  if (!document.fullscreenElement && detecting) {
    markRuleFail('rule-fullscreen');
    if (warn) { warn.classList.remove('hidden'); setTimeout(() => warn.classList.add('hidden'), 5000); }
  } else {
    if (warn) warn.classList.add('hidden');
  }
});
