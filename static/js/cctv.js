/* CCTV Analysis logic */
let cctvActive = false;
let uploadedFile = null;
let timelineEvents = [];

// Upload zone drag & drop
const uploadZone = document.getElementById('upload-zone');
const fileInput = document.getElementById('video-file');

if (uploadZone) {
  uploadZone.addEventListener('click', () => fileInput && fileInput.click());
  uploadZone.addEventListener('dragover', e => {
    e.preventDefault();
    uploadZone.style.borderColor = '#7aa2f7';
    uploadZone.style.background = 'rgba(122,162,247,0.08)';
  });
  uploadZone.addEventListener('dragleave', () => {
    uploadZone.style.borderColor = '';
    uploadZone.style.background = '';
  });
  uploadZone.addEventListener('drop', e => {
    e.preventDefault();
    uploadZone.style.borderColor = '';
    uploadZone.style.background = '';
    const files = e.dataTransfer.files;
    if (files.length) {
      uploadedFile = files[0];
      uploadZone.querySelector('p').textContent = `📹 ${uploadedFile.name}`;
    }
  });
}

if (fileInput) {
  fileInput.addEventListener('change', () => {
    if (fileInput.files.length) {
      uploadedFile = fileInput.files[0];
      if (uploadZone) uploadZone.querySelector('p').textContent = `📹 ${uploadedFile.name}`;
    }
  });
}

async function uploadVideo() {
  if (!uploadedFile) {
    alert('Please select a video file first.');
    return;
  }

  const progress = document.getElementById('upload-progress');
  const fill = document.getElementById('progress-fill');
  const status = document.getElementById('upload-status');

  if (progress) progress.classList.remove('hidden');

  const formData = new FormData();
  formData.append('video', uploadedFile);

  try {
    const xhr = new XMLHttpRequest();
    xhr.upload.onprogress = e => {
      if (e.lengthComputable && fill) {
        const pct = (e.loaded / e.total) * 100;
        fill.style.width = pct + '%';
        if (status) status.textContent = `Uploading: ${Math.round(pct)}%`;
      }
    };

    xhr.onload = () => {
      const resp = JSON.parse(xhr.responseText);
      if (resp.success) {
        if (status) status.textContent = '✓ Upload complete! Ready to analyze.';
        if (fill) fill.style.width = '100%';
        addTimelineEvent('SYSTEM', 'Video uploaded successfully', 1.0);
      } else {
        if (status) status.textContent = 'Upload failed: ' + resp.error;
      }
    };

    xhr.open('POST', '/upload_video');
    xhr.send(formData);
  } catch (err) {
    if (status) status.textContent = 'Upload error: ' + err.message;
  }
}

async function connectIPCamera() {
  const url = document.getElementById('ip-url').value.trim();
  if (!url) {
    alert('Please enter an IP camera URL or RTSP stream URL.');
    return;
  }

  try {
    const res = await fetch('/load_ip_camera', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url })
    });
    const data = await res.json();
    if (data.success) {
      addTimelineEvent('SYSTEM', 'IP camera connected: ' + url, 1.0);
      alert('IP camera connected successfully!');
    } else {
      alert('Failed to connect: ' + data.error);
    }
  } catch (e) {
    alert('Connection error: ' + e.message);
  }
}

function startCCTV() {
  cctvActive = true;
  const streamImg = document.getElementById('cctv-stream');
  const overlay = document.getElementById('cctv-overlay');

  if (streamImg) {
    streamImg.src = '/cctv_feed?' + Date.now();
    streamImg.style.display = 'block';
    streamImg.onerror = () => {
      streamImg.style.display = 'none';
      if (overlay) overlay.style.display = 'flex';
    };
  }

  if (overlay) overlay.style.display = 'none';
  document.getElementById('cctv-start').classList.add('hidden');
  document.getElementById('cctv-stop').classList.remove('hidden');

  addTimelineEvent('SYSTEM', 'CCTV analysis started', 1.0);

  // Poll for alerts
  startAlertPolling();
}

function stopCCTV() {
  cctvActive = false;
  const streamImg = document.getElementById('cctv-stream');
  if (streamImg) { streamImg.src = ''; streamImg.style.display = 'none'; }

  const overlay = document.getElementById('cctv-overlay');
  if (overlay) overlay.style.display = 'flex';

  document.getElementById('cctv-start').classList.remove('hidden');
  document.getElementById('cctv-stop').classList.add('hidden');

  addTimelineEvent('SYSTEM', 'CCTV analysis stopped', 1.0);
  fetch('/stop_cctv', { method: 'POST' }).catch(() => {});
}

let pollInterval = null;
function startAlertPolling() {
  if (pollInterval) clearInterval(pollInterval);
  pollInterval = setInterval(async () => {
    if (!cctvActive) { clearInterval(pollInterval); return; }
    try {
      const res = await fetch('/api/logs');
      const logs = await res.json();
      if (logs.length > timelineEvents.length) {
        const newLogs = logs.slice(timelineEvents.length);
        newLogs.forEach(log => {
          addTimelineEvent(log.detected_object, `Detected by ${log.student_name || 'CCTV'}`, log.confidence);
          playAlertSound();
          showCCTVAlert(log.detected_object);
        });
      }
    } catch (e) {}
  }, 2000);
}

function addTimelineEvent(label, detail, conf) {
  const timeline = document.getElementById('cctv-timeline');
  if (!timeline) return;

  const empty = timeline.querySelector('.timeline-empty');
  if (empty) empty.remove();

  const now = new Date().toLocaleTimeString();
  const event = document.createElement('div');
  event.className = 'timeline-event';
  event.innerHTML = `
    <span class="event-time">${now}</span>
    <span class="event-label">${label}</span>
    <span>${detail}</span>
    <span class="event-conf">${(conf * 100).toFixed(0)}%</span>
  `;
  timeline.insertBefore(event, timeline.firstChild);
  timelineEvents.push({ label, detail, conf, time: now });
  if (timeline.children.length > 20) timeline.removeChild(timeline.lastChild);
}

let alertTimeout = null;
function showCCTVAlert(label) {
  const alertEl = document.getElementById('cctv-alert');
  if (!alertEl) return;
  alertEl.innerHTML = `⚠ ${label.toUpperCase()} DETECTED`;
  alertEl.classList.remove('hidden');
  clearTimeout(alertTimeout);
  alertTimeout = setTimeout(() => alertEl.classList.add('hidden'), 3000);
}

function playAlertSound() {
  try {
    const el = document.getElementById('alert-sound');
    if (el) { el.currentTime = 0; el.play().catch(() => {}); }
  } catch (e) {}

  try {
    const ac = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ac.createOscillator();
    const gain = ac.createGain();
    osc.connect(gain); gain.connect(ac.destination);
    osc.type = 'square';
    osc.frequency.setValueAtTime(880, ac.currentTime);
    osc.frequency.setValueAtTime(660, ac.currentTime + 0.1);
    gain.gain.setValueAtTime(0.2, ac.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + 0.35);
    osc.start(); osc.stop(ac.currentTime + 0.35);
  } catch (e) {}
}
