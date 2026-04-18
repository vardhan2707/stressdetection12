"""
Camera-based heart rate detection module.
Uses WebRTC (getUserMedia) to capture video, extracts red channel intensity,
and estimates BPM from pulse peaks over ~10 seconds.
"""

import streamlit.components.v1 as components


def get_camera_hr_html() -> str:
    """Return the HTML/JS for the camera heart rate detection component."""
    return r"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    .camera-hr-container {
      font-family: system-ui, -apple-system, sans-serif;
      max-width: 480px;
      margin: 0 auto;
      padding: 16px;
      background: #1e293b;
      border-radius: 12px;
      color: #e2e8f0;
    }
    .camera-hr-container h3 {
      margin: 0 0 12px 0;
      font-size: 1rem;
      color: #94a3b8;
    }
    .camera-hr-container video, .camera-hr-container canvas {
      width: 100%;
      max-width: 320px;
      border-radius: 8px;
      background: #0f172a;
      display: block;
      margin: 0 auto 12px;
    }
    .camera-hr-container canvas { display: none; }
    .camera-hr-container button {
      background: #3b82f6;
      color: white;
      border: none;
      padding: 10px 20px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 14px;
      width: 100%;
      margin-bottom: 12px;
    }
    .camera-hr-container button:hover { background: #2563eb; }
    .camera-hr-container button:disabled {
      background: #64748b;
      cursor: not-allowed;
    }
    .camera-hr-container button.use-btn {
      background: #22c55e;
      margin-top: 8px;
    }
    .camera-hr-container button.use-btn:hover { background: #16a34a; }
    .camera-hr-container .status {
      font-size: 13px;
      color: #94a3b8;
      margin: 8px 0;
      min-height: 20px;
    }
    .camera-hr-container .bpm-display {
      font-size: 28px;
      font-weight: 700;
      color: #22c55e;
      margin: 8px 0;
    }
    .camera-hr-container .error { color: #f87171; }
  </style>
</head>
<body>
  <div class="camera-hr-container">
    <h3>📷 Camera Heart Rate Detection</h3>
    <button id="startBtn">Start Camera Heart Rate Measurement</button>
    <video id="video" autoplay playsinline muted></video>
    <canvas id="canvas"></canvas>
    <div id="status" class="status"></div>
    <div id="bpmDisplay" class="bpm-display"></div>
    <button id="useBtn" class="use-btn" style="display:none;">Use this heart rate for stress prediction</button>
  </div>

  <script>
  (function() {
    const video = document.getElementById('video');
    const canvas = document.getElementById('canvas');
    const ctx = canvas.getContext('2d');
    const startBtn = document.getElementById('startBtn');
    const statusEl = document.getElementById('status');
    const bpmDisplay = document.getElementById('bpmDisplay');
    const useBtn = document.getElementById('useBtn');

    const SAMPLE_INTERVAL_MS = 50;
    const DURATION_MS = 10000;
    const MIN_BPM = 40;
    const MAX_BPM = 200;

    let stream = null;
    let isMeasuring = false;
    let samples = [];
    let animationId = null;

    function setStatus(msg, isError) {
      statusEl.textContent = msg;
      statusEl.className = 'status' + (isError ? ' error' : '');
    }

    function findPeaks(signal, windowSize) {
      const peaks = [];
      const half = Math.floor(windowSize / 2);
      for (let i = half; i < signal.length - half; i++) {
        let isPeak = true;
        for (let j = i - half; j <= i + half; j++) {
          if (j !== i && signal[j] >= signal[i]) {
            isPeak = false;
            break;
          }
        }
        if (isPeak) peaks.push(i);
      }
      return peaks;
    }

    function movingAverage(signal, window) {
      const out = [];
      for (let i = 0; i < signal.length; i++) {
        let sum = 0, n = 0;
        for (let j = Math.max(0, i - window); j <= Math.min(signal.length - 1, i + window); j++) {
          sum += signal[j];
          n++;
        }
        out.push(sum / n);
      }
      return out;
    }

    function estimateBPM(samples) {
      if (samples.length < 20) return null;
      const mean = samples.reduce((a, b) => a + b, 0) / samples.length;
      const detrended = samples.map(s => s - mean);
      const window = Math.max(3, Math.floor(1000 / SAMPLE_INTERVAL_MS));
      const smoothed = movingAverage(detrended, window);
      const sampleRate = 1000 / SAMPLE_INTERVAL_MS;
      const windowSize = Math.max(5, Math.floor(sampleRate * 0.4));
      const peaks = findPeaks(Array.from(smoothed), windowSize);
      if (peaks.length < 3) return null;
      const intervals = [];
      for (let i = 1; i < peaks.length; i++) {
        intervals.push((peaks[i] - peaks[i-1]) * SAMPLE_INTERVAL_MS);
      }
      const validIntervals = intervals.filter(ms => {
        const bpm = 60000 / ms;
        return bpm >= MIN_BPM && bpm <= MAX_BPM;
      });
      if (validIntervals.length < 2) return null;
      const avgInterval = validIntervals.reduce((a, b) => a + b, 0) / validIntervals.length;
      return Math.round(60000 / avgInterval);
    }

    function captureFrame() {
      if (!isMeasuring || !video.videoWidth) return;
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      ctx.drawImage(video, 0, 0);
      const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const data = imgData.data;
      let sum = 0, count = 0;
      for (let i = 0; i < data.length; i += 4) {
        sum += data[i];
        count++;
      }
      samples.push(count > 0 ? sum / count : 0);
    }

    async function startMeasurement() {
      try {
        startBtn.disabled = true;
        setStatus('Requesting camera access...');
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } });
        video.srcObject = stream;
        await video.play();
        setStatus('Camera ready. Hold your finger over the lens (or use face) and keep still...');
        await new Promise(r => setTimeout(r, 500));
        samples = [];
        isMeasuring = true;
        const startTime = Date.now();
        setStatus('Detecting pulse... (10 seconds)');

        function tick() {
          if (!isMeasuring) return;
          const elapsed = Date.now() - startTime;
          if (elapsed >= DURATION_MS) {
            isMeasuring = false;
            stream.getTracks().forEach(t => t.stop());
            stream = null;
            video.srcObject = null;
            startBtn.disabled = false;
            const bpm = estimateBPM(samples);
            if (bpm !== null) {
              bpmDisplay.textContent = 'Heart Rate: ' + bpm + ' bpm';
              useBtn.style.display = 'block';
              useBtn.onclick = function() {
                const url = new URL(window.parent.location.href);
                url.searchParams.set('camera_hr', String(bpm));
                window.parent.location.href = url.toString();
              };
              setStatus('Measurement complete.');
            } else {
              setStatus('Could not detect pulse. Try again with better lighting and hold finger still.', true);
              bpmDisplay.textContent = '';
            }
            return;
          }
          captureFrame();
          animationId = setTimeout(tick, SAMPLE_INTERVAL_MS);
        }
        tick();
      } catch (err) {
        setStatus('Camera error: ' + (err.message || 'Permission denied'), true);
        startBtn.disabled = false;
      }
    }

    startBtn.onclick = startMeasurement;
  })();
  </script>
</body>
</html>
"""


def render_camera_hr_component(height: int = 420) -> None:
    """Render the camera heart rate detection component in Streamlit."""
    components.html(get_camera_hr_html(), height=height, scrolling=False)
