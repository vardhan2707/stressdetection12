"""
Live camera stress detection component.

Runs fully in-browser using MediaPipe FaceMesh:
- Eye strain (based on eye openness + blink rate)
- Facial tension (brow "furrow" proxy + lip press proxy)
- Head pose (yaw/pitch/roll approximations)

This is meant to be demo-friendly and visually impressive rather than medically accurate.
"""

import streamlit.components.v1 as components


def get_camera_stress_html() -> str:
    # Inline the modular JS files to keep the Streamlit component self-contained.
    from pathlib import Path

    base_dir = Path(__file__).resolve().parent
    calc_js = (base_dir / "utils" / "stressCalculator.js").read_text(encoding="utf-8")
    contrib_js = (base_dir / "utils" / "contributionCalculator.js").read_text(encoding="utf-8")
    keystroke_js = (base_dir / "utils" / "keystrokeTracker.js").read_text(encoding="utf-8")
    expl_js = (base_dir / "services" / "explainer.js").read_text(encoding="utf-8")
    pred_js = (base_dir / "services" / "predictor.js").read_text(encoding="utf-8")
    sugg_js = (base_dir / "services" / "suggestions.js").read_text(encoding="utf-8")
    typing_js = (base_dir / "services" / "typingStressCalculator.js").read_text(encoding="utf-8")

    html = r"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    :root{
      --bg:#0b1220;
      --panel:rgba(255,255,255,0.06);
      --panel2:rgba(255,255,255,0.04);
      --border:rgba(0,229,255,0.16);
      --accent:#00e5ff;
      --accent2:#7c3aed;
      --good:#22c55e;
      --warn:#f59e0b;
      --bad:#ef4444;
      --text:#e6eefc;
      --muted:#93a4bd;
    }
    body{ margin:0; background:transparent; font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Inter, Arial; }
    .wrap{
      max-width: 1100px;
      margin: 0 auto;
      padding: 14px;
      color: var(--text);
    }
    .card{
      background: linear-gradient(135deg, var(--panel), var(--panel2));
      border: 1px solid var(--border);
      border-radius: 18px;
      box-shadow: 0 18px 60px rgba(0,0,0,0.45);
      overflow:hidden;
    }
    .head{
      display:flex; align-items:center; justify-content:space-between;
      padding: 14px 16px;
      border-bottom: 1px solid rgba(255,255,255,0.06);
      background:
        radial-gradient(700px 260px at 20% 0%, rgba(0,229,255,0.14), transparent 60%),
        radial-gradient(700px 260px at 90% 0%, rgba(124,58,237,0.14), transparent 60%);
    }
    .title{
      display:flex; gap:10px; align-items:center;
      font-weight:800; letter-spacing:0.2px;
    }
    .badge{
      font-size:12px; padding:4px 10px; border-radius:999px;
      border:1px solid rgba(255,255,255,0.10);
      color: var(--muted);
      background: rgba(0,0,0,0.18);
    }
    .grid{
      display:grid;
      grid-template-columns: 1.45fr 1fr;
      gap: 14px;
      padding: 14px;
    }
    @media (max-width: 920px){
      .grid{ grid-template-columns: 1fr; }
    }
    .stage{
      position:relative;
      background: rgba(0,0,0,0.24);
      border:1px solid rgba(255,255,255,0.06);
      border-radius: 16px;
      overflow:hidden;
      min-height: 420px;
      z-index: 1;
    }
    video, canvas{
      position:absolute; inset:0;
      width:100%; height:100%;
      object-fit: cover;
      /* Prevent the video/canvas layer from eating clicks. */
      pointer-events: none;
    }
    .controls{
      display:flex; gap:10px; flex-wrap:wrap;
      padding: 12px 14px;
      border-top: 1px solid rgba(255,255,255,0.06);
      align-items:center;
      background: rgba(0,0,0,0.12);
      position: relative;
      z-index: 5;
      pointer-events: auto;
    }
    .controls button{ position: relative; z-index: 6; pointer-events: auto; }
    button{
      appearance:none;
      border:1px solid rgba(0,229,255,0.22);
      color:#07101a;
      background: linear-gradient(135deg, rgba(0,229,255,0.95), rgba(124,58,237,0.85));
      border-radius: 12px;
      padding: 10px 12px;
      font-weight:800;
      cursor:pointer;
      box-shadow: 0 14px 38px rgba(0,229,255,0.12);
    }
    button.secondary{
      background: rgba(255,255,255,0.06);
      border:1px solid rgba(255,255,255,0.12);
      color: var(--text);
      box-shadow:none;
      font-weight:700;
    }
    button:disabled{ opacity:.55; cursor:not-allowed; }
    .status{ color: var(--muted); font-size: 13px; }
    .panel{
      background: rgba(0,0,0,0.18);
      border:1px solid rgba(255,255,255,0.06);
      border-radius: 16px;
      padding: 14px;
      display:flex;
      flex-direction:column;
      gap: 12px;
      position: relative;
      z-index: 2;
      pointer-events: auto;
    }
    .kpi-grid{
      display:grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }
    .kpi{
      background: linear-gradient(135deg, rgba(255,255,255,0.06), rgba(255,255,255,0.03));
      border: 1px solid rgba(0,229,255,0.14);
      border-radius: 14px;
      padding: 12px;
    }
    .kpi .label{ color: var(--muted); font-size: 12px; letter-spacing: 0.3px; }
    .kpi .value{ font-size: 22px; font-weight: 900; margin-top: 6px; }
    .bar{
      height: 10px;
      border-radius: 999px;
      background: rgba(255,255,255,0.06);
      border:1px solid rgba(255,255,255,0.08);
      overflow:hidden;
    }
    .bar > div{
      height:100%;
      width: 0%;
      background: linear-gradient(90deg, rgba(34,197,94,0.95), rgba(245,158,11,0.95), rgba(239,68,68,0.95));
      border-radius:999px;
      transition: width 180ms ease;
    }
    .small{
      font-size: 12px;
      color: var(--muted);
      line-height: 1.35;
    }
    .row{ display:flex; justify-content:space-between; gap:10px; align-items:center; }
    .mono{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
    .pill{
      padding: 6px 10px;
      border-radius: 999px;
      border: 1px solid rgba(255,255,255,0.10);
      background: rgba(0,0,0,0.18);
      color: var(--muted);
      font-size: 12px;
      white-space:nowrap;
    }
    .camOn{
      border-color: rgba(34,197,94,0.30);
      background: rgba(34,197,94,0.10);
      color: rgba(182,247,199,0.95);
      font-weight: 900;
    }
    .camOff{
      border-color: rgba(255,255,255,0.10);
      background: rgba(255,255,255,0.04);
      color: var(--muted);
      font-weight: 800;
    }

    .inputRow{{ display:flex; gap:10px; flex-wrap:wrap; }}
    .field{{ flex: 1 1 30%; min-width: 120px; }}
    .field label{{ display:block; font-size:12px; color: var(--muted); margin-bottom:6px; }}
    .field input{{
      width:100%;
      border-radius: 12px;
      border: 1px solid rgba(255,255,255,0.12);
      background: rgba(0,0,0,0.18);
      padding: 10px 10px;
      color: var(--text);
      outline: none;
    }}
    .scoreCard{{
      border-radius: 16px;
      border: 1px solid rgba(255,255,255,0.10);
      background: linear-gradient(135deg, rgba(255,255,255,0.06), rgba(255,255,255,0.03));
      padding: 12px;
    }}
    .scoreTop{{ display:flex; justify-content:space-between; gap:12px; align-items:baseline; }}
    .scoreNum{{ font-size: 34px; font-weight: 950; letter-spacing: -0.6px; }}
    .levelPill{{
      padding: 6px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 900;
      letter-spacing: 0.3px;
      border: 1px solid rgba(255,255,255,0.12);
      background: rgba(0,0,0,0.18);
      white-space:nowrap;
    }}
    .lvlLOW{{ color: rgba(34,197,94,0.95); border-color: rgba(34,197,94,0.25); }}
    .lvlMEDIUM{{ color: rgba(245,158,11,0.95); border-color: rgba(245,158,11,0.25); }}
    .lvlHIGH{{ color: rgba(239,68,68,0.95); border-color: rgba(239,68,68,0.25); }}

    .whyList{{ display:flex; flex-direction:column; gap:8px; }}
    .whyItem{{ display:flex; justify-content:space-between; gap:10px; font-size: 13px; }}
    .whyItem span{{ color: var(--muted); }}
    .sparkWrap{{ height: 62px; }}
    #histCanvas{{ width:100%; height:62px; }}

    .contribRow{{
      display:grid;
      grid-template-columns: 1fr auto;
      gap:10px;
      align-items:center;
      font-size: 13px;
    }}
    .contribLabel{{ color: rgba(230,238,252,0.92); font-weight: 700; }}
    .contribPct{{ color: var(--muted); font-weight: 800; }}
    .contribBar{{
      grid-column: 1 / -1;
      height: 10px;
      border-radius: 999px;
      background: rgba(255,255,255,0.06);
      border:1px solid rgba(255,255,255,0.08);
      overflow:hidden;
    }}
    .contribFill{{
      height:100%;
      width:0%;
      border-radius: 999px;
      background: linear-gradient(90deg, rgba(34,197,94,0.95), rgba(245,158,11,0.95), rgba(239,68,68,0.95));
      transition: width 250ms ease;
    }}

    .trendWrap{{ height: 140px; }}
    #trendChart{{ width:100%; height:140px; }}

    .typingSection{{ display:flex; flex-direction:column; gap:10px; position:relative; z-index:4; }}
    .typingHead{{ display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }}
    #typingArea{{
      width:100%;
      min-height: 88px;
      border-radius: 12px;
      border: 1px solid rgba(255,255,255,0.12);
      background: rgba(0,0,0,0.22);
      padding: 10px 12px;
      color: var(--text);
      font-size: 14px;
      resize: vertical;
      outline: none;
      position: relative;
      z-index: 6;
      pointer-events: auto;
      touch-action: manipulation;
    }}
    .typingInsights{{
      border-radius: 14px;
      border: 1px solid rgba(0,229,255,0.14);
      background: linear-gradient(135deg, rgba(255,255,255,0.05), rgba(255,255,255,0.02));
      padding: 12px;
      display:flex;
      flex-direction:column;
      gap: 10px;
      position: relative;
      z-index: 3;
    }}
    .typingMetrics{{ display:grid; grid-template-columns: 1fr 1fr 1fr; gap:8px; }}
    @media (max-width: 520px){{
      .typingMetrics{{ grid-template-columns: 1fr; }}
    }}
    .typingMetric{{ font-size: 12px; color: var(--muted); }}
    .typingMetric strong{{ display:block; color: var(--text); font-size: 15px; margin-top:4px; font-weight:800; }}
    .typingLevelRow{{ display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
    .typingDot{{ width:12px; height:12px; border-radius:999px; flex-shrink:0; box-shadow: 0 0 0 2px rgba(0,0,0,0.35); }}
    .dotLOW{{ background: var(--good); }}
    .dotMEDIUM{{ background: var(--warn); }}
    .dotHIGH{{ background: var(--bad); }}
    .dotNA{{ background: rgba(147,164,189,0.45); box-shadow: none; }}
    .typingFeedback{{ font-size: 12px; color: rgba(245,158,11,0.95); line-height:1.4; min-height: 1.2em; }}
    .typingTrendWrap{{ height: 72px; margin-top:4px; }}
    #typingTrendChart{{ width:100%; height:72px; }}
    .blendNote{{ font-size: 11px; color: var(--muted); margin-top:6px; line-height:1.35; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <div class="head">
        <div class="title">
          <span style="display:inline-flex;width:26px;height:26px;border-radius:10px;align-items:center;justify-content:center;background:rgba(0,229,255,0.10);border:1px solid rgba(0,229,255,0.22);">
            <span style="color:rgba(0,229,255,0.95);font-weight:900;">◉</span>
          </span>
          <div>
            <div>🎥 Live Camera Stress Detection</div>
            <div class="small">Eye strain • facial tension • head pose (demo signals)</div>
          </div>
        </div>
        <div class="badge mono" id="fpsBadge">FPS: --</div>
      </div>

      <div class="grid">
        <div>
          <div class="stage">
            <video id="video" autoplay playsinline muted></video>
            <canvas id="overlay"></canvas>
          </div>
          <div class="controls">
            <button id="startBtn">Start webcam</button>
            <button id="stopBtn" class="secondary" disabled>Stop</button>
            <button id="toggleMeshBtn" class="secondary" disabled>Toggle mesh</button>
            <div class="status" id="status">Ready.</div>
          </div>
        </div>

        <div class="panel">
          <div class="row">
            <div class="pill camOff" id="camStatePill">Camera: OFF</div>
            <div class="pill">Lighting: <span id="lightTxt">--</span></div>
            <div class="pill">Face: <span id="faceTxt">--</span></div>
          </div>

          <div class="kpi-grid">
            <div class="kpi">
              <div class="label">Eye strain score</div>
              <div class="value" id="eyeScore">--</div>
              <div class="bar"><div id="eyeBar"></div></div>
              <div class="small">Uses eye openness + blink rate trend.</div>
            </div>
            <div class="kpi">
              <div class="label">Facial tension score</div>
              <div class="value" id="tenseScore">--</div>
              <div class="bar"><div id="tenseBar"></div></div>
              <div class="small">Proxy from brow distance + lip press.</div>
            </div>
            <div class="kpi" style="grid-column: 1 / -1;">
              <div class="label">Head pose (approx)</div>
              <div class="row" style="margin-top:8px;">
                <div class="pill mono">yaw: <span id="yaw">--</span>°</div>
                <div class="pill mono">pitch: <span id="pitch">--</span>°</div>
                <div class="pill mono">roll: <span id="roll">--</span>°</div>
              </div>
              <div class="small" style="margin-top:8px;">Try turning your head left/right and nodding to see changes.</div>
            </div>
          </div>

          <div class="kpi" style="grid-column: 1 / -1;">
            <div class="label">User Context</div>
            <div class="inputRow" style="margin-top:10px;">
              <div class="field">
                <label for="sleepHours">Sleep Hours</label>
                <input id="sleepHours" type="number" min="0" max="12" step="0.5" value="7.0" />
              </div>
              <div class="field">
                <label for="workHours">Work Hours</label>
                <input id="workHours" type="number" min="0" max="16" step="0.5" value="8.0" />
              </div>
              <div class="field">
                <label for="screenTime">Screen Time</label>
                <input id="screenTime" type="number" min="0" max="16" step="0.5" value="6.0" />
              </div>
            </div>
            <div class="small" style="margin-top:8px;">These context inputs are combined with camera signals for a unified stress score.</div>
          </div>

          <div class="kpi" style="grid-column: 1 / -1;">
            <div class="row" style="align-items:flex-start;">
              <div style="flex:1;min-width:240px;">
                <div class="label">Live Metrics Panel</div>
                <div class="small" style="margin-top:8px;">Real-time view of visual + behavioral signals (demo).</div>
              </div>
              <label class="pill" style="display:inline-flex;align-items:center;gap:10px;user-select:none;">
                <input id="simCamToggle" type="checkbox" style="accent-color: var(--accent);" />
                Simulate camera signals
              </label>
            </div>
            <div class="kpi-grid" style="margin-top:10px;">
              <div class="kpi">
                <div class="label">Head movement score</div>
                <div class="value" id="headMoveScore">--</div>
                <div class="small">Derived from yaw/pitch/roll instability (0–100).</div>
              </div>
              <div class="kpi">
                <div class="label">Typing speed</div>
                <div class="value" id="typingSpeedKpi">--</div>
                <div class="small">Characters per minute (CPM).</div>
              </div>
              <div class="kpi">
                <div class="label">Typing latency</div>
                <div class="value" id="typingLatencyKpi">--</div>
                <div class="small">Avg inter-key delay (ms).</div>
              </div>
            </div>
            <div class="row" style="margin-top:10px;justify-content:space-between;">
              <div class="small">Recording: <span class="mono" id="recCount">0</span> samples (stored in your browser)</div>
              <div class="row">
                <button type="button" id="downloadRecBtn" class="secondary" style="padding:8px 12px;font-size:12px;">Download CSV</button>
                <button type="button" id="clearRecBtn" class="secondary" style="padding:8px 12px;font-size:12px;">Clear</button>
              </div>
            </div>
          </div>

          <div class="kpi typingSection" style="grid-column: 1 / -1;">
            <div class="typingHead">
              <div class="label" style="margin:0;">Typing Behavior Analysis</div>
              <button type="button" id="typingResetBtn" class="secondary" style="padding:8px 12px;font-size:12px;">Reset typing</button>
            </div>
            <div class="small">⌨️ Typing behavior is being analyzed in real-time across this page. (Privacy: only timing & counts, never your text.)</div>
            <textarea id="typingArea" name="typingStressProbe" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" placeholder="Click here, then type — we analyze rhythm and corrections (keystroke dynamics)."></textarea>
            <div class="small">Tracks key timing, inter-key latency, character count, and backspaces. Does not read or send your text content.</div>
          </div>

          <div class="typingInsights" id="typingInsightsCard">
            <div class="label" style="margin:0;">Typing Stress Insights</div>
            <div class="typingMetrics">
              <div class="typingMetric">Typing Speed <strong id="typingSpeedVal">--</strong> <span class="mono">CPM</span></div>
              <div class="typingMetric">Latency <strong id="typingLatencyVal">--</strong> <span class="mono">ms</span></div>
              <div class="typingMetric">Error Rate <strong id="typingErrVal">--</strong> <span class="mono">%</span></div>
            </div>
            <div class="typingLevelRow">
              <div class="row" style="flex:1; min-width:0;">
                <span class="small">Typing stress level</span>
                <span class="levelPill" id="typingStressLevel">--</span>
              </div>
              <span class="typingDot dotLOW" id="typingStressDot" title="typing stress"></span>
            </div>
            <div class="typingFeedback" id="typingLiveFeedback"></div>
            <div>
              <div class="small" style="margin-bottom:6px;">Typing stress trend (last 10 sessions)</div>
              <div class="typingTrendWrap">
                <canvas id="typingTrendChart"></canvas>
              </div>
            </div>
          </div>

          <div class="scoreCard" id="scoreCard">
            <div class="label">Multi-Modal Stress Index</div>
            <div class="scoreTop" style="margin-top:8px;">
              <div class="scoreNum" id="stressScore">--</div>
              <div class="levelPill" id="stressLevel">--</div>
            </div>
            <div class="bar" style="margin-top:10px;"><div id="stressBar"></div></div>
            <div class="blendNote" id="blendNote">Visual + context base blended with typing (80% / 20%) when you type.</div>
          </div>

          <div class="kpi" style="grid-column: 1 / -1;">
            <div class="label">Why this stress level</div>
            <div class="whyList" id="whyList" style="margin-top:10px;"></div>
          </div>

          <div class="kpi" style="grid-column: 1 / -1;">
            <div class="label">Future Stress Prediction</div>
            <div class="small" id="futureWarn" style="margin-top:10px;">—</div>
          </div>

          <div class="kpi" style="grid-column: 1 / -1;">
            <div class="label">Smart Suggestions</div>
            <div class="small" id="suggestions" style="margin-top:10px;">—</div>
          </div>

          <div class="kpi" style="grid-column: 1 / -1;">
            <div class="label">Stress Trend</div>
            <div class="trendWrap" style="margin-top:8px;">
              <canvas id="trendChart"></canvas>
            </div>
            <div class="small">Stored in your browser (localStorage). Keeps the last 10 samples.</div>
          </div>

          <div class="small">
            Tips: sit ~40–70cm from camera, face the screen, even lighting. This is a demo signal—NOT a medical diagnosis.
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- MediaPipe (CDN) -->
  <script src="https://cdn.jsdelivr.net/npm/@mediapipe/camera_utils@0.3.1640029074/camera_utils.js" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/npm/@mediapipe/drawing_utils@0.3.1620248257/drawing_utils.js" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh@0.4.1633559619/face_mesh.js" crossorigin="anonymous"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>

  <script>
  /*__CALC_JS__*/
  </script>
  <script>
  /*__CONTRIB_JS__*/
  </script>
  <script>
  /*__EXPL_JS__*/
  </script>
  <script>
  /*__PRED_JS__*/
  </script>
  <script>
  /*__SUGG_JS__*/
  </script>
  <script>
  /*__KEYSTROKE_JS__*/
  </script>
  <script>
  /*__TYPING_JS__*/
  </script>

  <script>
  (function(){
    const video = document.getElementById('video');
    const overlay = document.getElementById('overlay');
    const ctx = overlay.getContext('2d');
    const startBtn = document.getElementById('startBtn');
    const stopBtn = document.getElementById('stopBtn');
    const toggleMeshBtn = document.getElementById('toggleMeshBtn');
    const statusEl = document.getElementById('status');
    const fpsBadge = document.getElementById('fpsBadge');

    const lightTxt = document.getElementById('lightTxt');
    const faceTxt  = document.getElementById('faceTxt');

    const eyeScoreEl = document.getElementById('eyeScore');
    const tenseScoreEl = document.getElementById('tenseScore');
    const eyeBar = document.getElementById('eyeBar');
    const tenseBar = document.getElementById('tenseBar');

    const yawEl = document.getElementById('yaw');
    const pitchEl = document.getElementById('pitch');
    const rollEl = document.getElementById('roll');

    const sleepEl = document.getElementById('sleepHours');
    const workEl = document.getElementById('workHours');
    const screenEl = document.getElementById('screenTime');

    const stressScoreEl = document.getElementById('stressScore');
    const stressLevelEl = document.getElementById('stressLevel');
    const stressBar = document.getElementById('stressBar');
    const whyListEl = document.getElementById('whyList');
    const futureWarnEl = document.getElementById('futureWarn');
    const suggestionsEl = document.getElementById('suggestions');
    const trendCanvas = document.getElementById('trendChart');

    const camStatePill = document.getElementById('camStatePill');
    const simCamToggle = document.getElementById('simCamToggle');
    const headMoveScoreEl = document.getElementById('headMoveScore');
    const typingSpeedKpi = document.getElementById('typingSpeedKpi');
    const typingLatencyKpi = document.getElementById('typingLatencyKpi');
    const recCountEl = document.getElementById('recCount');
    const downloadRecBtn = document.getElementById('downloadRecBtn');
    const clearRecBtn = document.getElementById('clearRecBtn');

    const typingArea = document.getElementById('typingArea');
    const typingResetBtn = document.getElementById('typingResetBtn');
    const typingSpeedVal = document.getElementById('typingSpeedVal');
    const typingLatencyVal = document.getElementById('typingLatencyVal');
    const typingErrVal = document.getElementById('typingErrVal');
    const typingStressLevelEl = document.getElementById('typingStressLevel');
    const typingStressDot = document.getElementById('typingStressDot');
    const typingLiveFeedback = document.getElementById('typingLiveFeedback');
    const typingTrendCanvas = document.getElementById('typingTrendChart');
    const blendNoteEl = document.getElementById('blendNote');

    let camera = null;
    let showMesh = true;
    let lastTs = performance.now();
    let fpsSmooth = 0;

    // Rolling state for blink estimation + strain
    const eyeOpennessHist = [];
    const maxHist = 90; // ~3 seconds at 30fps
    let blinkCountWindow = [];

    function setStatus(msg, isErr){
      statusEl.textContent = msg;
      statusEl.style.color = isErr ? '#f87171' : 'var(--muted)';
    }

    // Surface JS errors in the UI (helps when the button appears "dead").
    window.addEventListener('error', (e) => {
      try { setStatus('JS error: ' + (e.message || 'unknown'), true); } catch {}
    });
    window.addEventListener('unhandledrejection', (e) => {
      try { setStatus('JS promise error: ' + (e.reason && e.reason.message ? e.reason.message : String(e.reason)), true); } catch {}
    });

    // Prove that JS is running.
    setStatus('UI loaded. Click Start webcam.', false);

    function clamp(x,a,b){ return Math.max(a, Math.min(b, x)); }
    function lerp(a,b,t){ return a + (b-a)*t; }
    function dist(a,b){
      const dx=a.x-b.x, dy=a.y-b.y;
      return Math.sqrt(dx*dx+dy*dy);
    }

    // Eye openness proxy using landmark distances (normalized)
    // We compute per-eye "vertical / horizontal" ratio similar to EAR.
    function eyeRatio(lm, upperIdx, lowerIdx, leftIdx, rightIdx){
      const up = lm[upperIdx], low = lm[lowerIdx], l = lm[leftIdx], r = lm[rightIdx];
      const v = dist(up, low);
      const h = dist(l, r);
      if (!h) return 0;
      return v / h;
    }

    // Very light head-pose approximation from 2D landmarks.
    // yaw: nose x offset relative to eye-midpoint, normalized by eye distance
    // pitch: nose y offset relative to eye-midpoint, normalized by eye distance
    // roll: slope angle between eyes
    function headPoseApprox(lm){
      const leftEyeOuter = lm[33];
      const rightEyeOuter = lm[263];
      const noseTip = lm[1];
      const dx = rightEyeOuter.x - leftEyeOuter.x;
      const dy = rightEyeOuter.y - leftEyeOuter.y;
      const eyeDist = Math.sqrt(dx*dx + dy*dy) || 1e-6;
      const mid = { x: (leftEyeOuter.x + rightEyeOuter.x)/2, y: (leftEyeOuter.y + rightEyeOuter.y)/2 };
      const yaw = ((noseTip.x - mid.x) / eyeDist) * 55;   // scale to degrees-ish
      const pitch = ((noseTip.y - mid.y) / eyeDist) * -55; // invert so up is positive-ish
      const roll = Math.atan2(dy, dx) * (180/Math.PI);
      return { yaw: clamp(yaw, -45, 45), pitch: clamp(pitch, -35, 35), roll: clamp(roll, -30, 30) };
    }

    // Lighting estimation via average luma from a tiny downsample.
    function estimateLighting(){
      const w = overlay.width, h = overlay.height;
      if (!w || !h) return null;
      const sampleW = 64, sampleH = 36;
      const tmp = document.createElement('canvas');
      tmp.width = sampleW; tmp.height = sampleH;
      const tctx = tmp.getContext('2d');
      tctx.drawImage(video, 0, 0, sampleW, sampleH);
      const data = tctx.getImageData(0,0,sampleW,sampleH).data;
      let sum = 0, n = 0;
      for (let i=0;i<data.length;i+=4){
        const r=data[i], g=data[i+1], b=data[i+2];
        const y = 0.2126*r + 0.7152*g + 0.0722*b;
        sum += y; n++;
      }
      const luma = sum / (n||1);
      return luma;
    }

    function labelLighting(luma){
      if (luma === null) return '--';
      if (luma < 55) return 'low';
      if (luma < 110) return 'ok';
      if (luma < 190) return 'good';
      return 'bright';
    }

    function scoreToText(score){
      if (score < 33) return 'LOW';
      if (score < 66) return 'MED';
      return 'HIGH';
    }

    function updateBars(eyeScore, tenseScore){
      eyeScoreEl.textContent = `${Math.round(eyeScore)} (${scoreToText(eyeScore)})`;
      tenseScoreEl.textContent = `${Math.round(tenseScore)} (${scoreToText(tenseScore)})`;
      eyeBar.style.width = `${clamp(eyeScore,0,100)}%`;
      tenseBar.style.width = `${clamp(tenseScore,0,100)}%`;
    }

    function renderContributionBars(contributions){
      const items = Array.isArray(contributions) ? contributions : [];
      whyListEl.innerHTML = items.map((c) => {
        const pct = Math.max(0, Math.min(100, Number(c.value)||0));
        return `
          <div class="contribRow">
            <div class="contribLabel">${c.factor}</div>
            <div class="contribPct">${pct}%</div>
            <div class="contribBar"><div class="contribFill" style="width:${pct}%;"></div></div>
          </div>
        `;
      }).join('') || '<div class="small">—</div>';
    }

    let trendChart = null;
    function ensureTrendChart(){
      if (trendChart || !window.Chart) return;
      trendChart = new Chart(trendCanvas, {
        type: 'line',
        data: { labels: [], datasets: [{ label: 'Stress Score', data: [], tension: 0.35, borderWidth: 2, pointRadius: 2 }] },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { display: true, ticks: { color: 'rgba(147,164,189,0.85)', maxTicksLimit: 6 } },
            y: { display: true, min: 0, max: 100, ticks: { color: 'rgba(147,164,189,0.85)', stepSize: 25 } },
          },
        }
      });
    }

    function updateTrendChart(series){
      ensureTrendChart();
      if (!trendChart) return;
      const s = series || [];
      trendChart.data.labels = s.map(x => {
        const d = new Date(x.ts);
        const hh = String(d.getHours()).padStart(2,'0');
        const mm = String(d.getMinutes()).padStart(2,'0');
        return `${hh}:${mm}`;
      });
      trendChart.data.datasets[0].data = s.map(x => Number(x.score)||0);
      trendChart.update('none');
    }

    function suggestionsFor(level){
      if (level === 'HIGH') return 'Take a break • Reduce screen time • Do a 2-minute breathing exercise';
      if (level === 'MEDIUM') return 'Consider a short break and a quick stretch';
      return "You're doing well — keep it up";
    }

    const LS_KEY = 'stress_history_v2';
    function loadHistory(){
      try{
        const raw = localStorage.getItem(LS_KEY);
        const arr = raw ? JSON.parse(raw) : [];
        return Array.isArray(arr) ? arr : [];
      }catch{ return []; }
    }
    function saveHistory(arr){
      try{ localStorage.setItem(LS_KEY, JSON.stringify(arr.slice(-10))); }catch{}
    }
    let history = loadHistory();
    updateTrendChart(history);

    const LS_TYPING = 'typing_stress_sessions_v1';
    function loadTypingHistory(){
      try{
        const raw = localStorage.getItem(LS_TYPING);
        const arr = raw ? JSON.parse(raw) : [];
        return Array.isArray(arr) ? arr : [];
      }catch{ return []; }
    }
    function saveTypingHistory(arr){
      try{ localStorage.setItem(LS_TYPING, JSON.stringify(arr.slice(-20))); }catch{}
    }
    let typingHistory = loadTypingHistory();

    let typingTrendChart = null;
    function ensureTypingTrendChart(){
      if (typingTrendChart || !window.Chart) return;
      typingTrendChart = new Chart(typingTrendCanvas, {
        type: 'line',
        data: { labels: [], datasets: [{ label: 'Typing stress', data: [], tension: 0.35, borderColor: 'rgba(124,58,237,0.9)', backgroundColor: 'rgba(124,58,237,0.12)', borderWidth: 2, pointRadius: 2, fill: true }] },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { display: true, ticks: { color: 'rgba(147,164,189,0.85)', maxTicksLimit: 6 } },
            y: { display: true, min: 0, max: 100, ticks: { color: 'rgba(147,164,189,0.85)', stepSize: 25 } },
          },
        }
      });
    }
    function updateTypingTrendChart(series){
      ensureTypingTrendChart();
      if (!typingTrendChart) return;
      const s = series || [];
      typingTrendChart.data.labels = s.map(x => {
        const d = new Date(x.ts);
        const hh = String(d.getHours()).padStart(2,'0');
        const mm = String(d.getMinutes()).padStart(2,'0');
        return `${hh}:${mm}`;
      });
      typingTrendChart.data.datasets[0].data = s.map(x => Number(x.score)||0);
      typingTrendChart.update('none');
    }
    updateTypingTrendChart(typingHistory);

    let lastCam = { eyeScore: 0, tenseScore: 0, pose: { yaw: 0, pitch: 0, roll: 0 } };
    let typingSessionTimer = null;

    window.eyeStrain = 0;
    window.facialTension = 0;
    window.headPoseScore = 0;
    let lastStressLogTs = 0;
    let simTimer = null;
    const simState = {
      eye: 28,
      tension: 24,
      pose: { yaw: 0, pitch: 0, roll: 0 },
      blinkPhase: 0,
    };

    // --- Recording (camera detection readings) ---
    const REC_KEY = 'camera_detection_recordings_v1';
    function loadRec(){
      try{
        const raw = localStorage.getItem(REC_KEY);
        const arr = raw ? JSON.parse(raw) : [];
        return Array.isArray(arr) ? arr : [];
      }catch{ return []; }
    }
    function saveRec(arr){
      try{ localStorage.setItem(REC_KEY, JSON.stringify(arr.slice(-300))); }catch{}
    }
    let recordings = loadRec(); // {ts, eye, tension, head, typing_cpm, typing_lat_ms, typing_err, score, level, mode}
    function updateRecCount(){
      if (recCountEl) recCountEl.textContent = String(recordings.length || 0);
    }
    updateRecCount();

    function toCsv(rows){
      const header = ['ts','eye_strain','facial_tension','head_movement','typing_cpm','typing_latency_ms','typing_error_rate','stress_score','stress_level','mode'];
      const esc = (v) => {
        const s = v == null ? '' : String(v);
        if (/[\",\n]/.test(s)) return '"' + s.replace(/\"/g,'""') + '"';
        return s;
      };
      const lines = [header.join(',')];
      for (const r of rows){
        lines.push([
          r.ts,
          r.eye,
          r.tension,
          r.head,
          r.typing_cpm,
          r.typing_lat_ms,
          r.typing_err,
          r.score,
          r.level,
          r.mode,
        ].map(esc).join(','));
      }
      return lines.join('\n');
    }
    function downloadText(filename, text){
      const blob = new Blob([text], { type: 'text/csv;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 500);
    }
    if (downloadRecBtn){
      downloadRecBtn.addEventListener('click', () => {
        const csv = toCsv(recordings);
        const d = new Date();
        const fn = `camera-stress-recordings-${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}.csv`;
        downloadText(fn, csv);
      });
    }
    if (clearRecBtn){
      clearRecBtn.addEventListener('click', () => {
        recordings = [];
        saveRec(recordings);
        updateRecCount();
        setStatus('Recordings cleared.', false);
      });
    }

    function renderTypingCard(tr){
      if (!tr) return;
      const cpm = tr.hasData ? Math.round(tr.typing_speed_cpm) : 0;
      const lat = tr.hasData ? Math.round(tr.avg_latency_ms) : 0;
      const errPct = tr.hasData ? (tr.error_rate * 100) : 0;
      typingSpeedVal.textContent = tr.hasData ? String(cpm) : '—';
      typingLatencyVal.textContent = tr.hasData ? String(lat) : '—';
      typingErrVal.textContent = tr.hasData ? errPct.toFixed(1) : '—';
      const tlvl = tr.hasData ? tr.level : null;
      typingStressLevelEl.textContent = tlvl || '—';
      typingStressLevelEl.className = 'levelPill' + (tlvl ? (' lvl' + tlvl) : '');
      typingStressDot.className = 'typingDot ' + (tlvl ? ('dot' + tlvl) : 'dotNA');

      let fb = '';
      if (tr.hasData){
        if (tlvl === 'HIGH' || cpm > 200){
          fb = 'You are typing aggressively → possible stress';
        } else if (tlvl === 'MEDIUM'){
          fb = 'Elevated typing pace — consider a short pause';
        } else {
          fb = 'Typing rhythm looks relaxed';
        }
      }
      typingLiveFeedback.textContent = fb;

      if (typingSpeedKpi) typingSpeedKpi.textContent = tr.hasData ? String(cpm) : '—';
      if (typingLatencyKpi) typingLatencyKpi.textContent = tr.hasData ? String(lat) : '—';
    }

    function scheduleTypingSessionLog(){
      if (typingSessionTimer) clearTimeout(typingSessionTimer);
      typingSessionTimer = setTimeout(() => {
        typingSessionTimer = null;
        const m = window.KeystrokeTracker.getMetrics();
        const tr = window.TypingStressCalculator.evaluate(m);
        if (!tr.hasData) return;
        const now = Date.now();
        typingHistory.push({ ts: now, score: tr.stressScore, level: tr.level });
        typingHistory = typingHistory.slice(-20);
        saveTypingHistory(typingHistory);
        updateTypingTrendChart(typingHistory);
      }, 5000);
    }

    function onTypingActivity(){
      updateStress(false);
      scheduleTypingSessionLog();
    }
    if (window.KeystrokeTracker){
      // Passive global typing capture across the entire module (no textbox focus required).
      if (window.KeystrokeTracker.attachGlobal) window.KeystrokeTracker.attachGlobal();
      // Keep textarea tracking too (helps mobile IME/paste cases).
      if (typingArea && window.KeystrokeTracker.attach) window.KeystrokeTracker.attach(typingArea);
      document.addEventListener('keydown', onTypingActivity, { capture: true });
    }
    if (typingResetBtn && typingArea){
      typingResetBtn.addEventListener('click', () => {
        if (typingSessionTimer) clearTimeout(typingSessionTimer);
        typingSessionTimer = null;
        typingArea.value = '';
        window.KeystrokeTracker.reset(typingArea);
        updateStress(false);
      });
    }

    let lastHistoryWrite = 0;
    function updateUnifiedScore({ eyeScore, tenseScore, pose }){
      lastCam = { eyeScore, tenseScore, pose };
      const sleep = Number(sleepEl.value);
      const work = Number(workEl.value);
      const screen = Number(screenEl.value);

      const calc = window.StressCalculator.calculate({
        eye_strain_score: eyeScore,
        facial_tension_score: tenseScore,
        head_pose: pose,
        sleep_hours: sleep,
        work_hours: work,
        screen_time: screen,
      });
      const camScore = calc.score;

      const metrics = window.KeystrokeTracker ? window.KeystrokeTracker.getMetrics() : {};
      const typingRes = window.TypingStressCalculator ? window.TypingStressCalculator.evaluate(metrics) : { hasData: false, stressScore: 30, level: 'LOW', typing_speed_cpm: 0, avg_latency_ms: 0, error_rate: 0 };
      renderTypingCard(typingRes);

      const typingMapped = Number(typingRes.stressScore) || 30;
      const hasTyping = !!typingRes.hasData;
      const score = hasTyping ? (camScore * 0.8 + typingMapped * 0.2) : camScore;
      const level = window.StressCalculator.classify(score);

      // Expose latest computed values for the recorder (no UI dependency).
      window.__lastUnified = {
        score: Number(score),
        level,
        eye: Number(eyeScore),
        tension: Number(tenseScore),
        head: Number(window.headPoseScore),
        typing_cpm: typingRes && typingRes.hasData ? Number(typingRes.typing_speed_cpm) : null,
        typing_lat_ms: typingRes && typingRes.hasData ? Number(typingRes.avg_latency_ms) : null,
        typing_err: typingRes && typingRes.hasData ? Number(typingRes.error_rate) : null,
        mode: (simCamToggle && simCamToggle.checked) ? 'simulated' : (faceTxt && faceTxt.textContent === 'tracked' ? 'live' : (faceTxt && faceTxt.textContent === 'simulated' ? 'simulated' : 'unknown')),
      };

      if (blendNoteEl){
        blendNoteEl.textContent = hasTyping
          ? `Blended index: visual + context base ${Math.round(camScore)} (80%) + typing signal ${Math.round(typingMapped)} (20%).`
          : 'Type in the box above to blend typing behavior (20%) into this index.';
      }

      stressScoreEl.textContent = String(Math.round(score));
      stressLevelEl.textContent = level;
      stressLevelEl.className = 'levelPill lvl' + level;
      stressBar.style.width = `${clamp(score,0,100)}%`;

      const contributions = window.ContributionCalculator.contributionsPercent({
        eye_strain_score: eyeScore,
        facial_tension_score: tenseScore,
        head_pose: pose,
        sleep_hours: sleep,
        work_hours: work,
        screen_time: screen,
      });
      renderContributionBars(contributions);

      const pred = window.StressPredictor.predictFuture({ current_level: level, screen_time: screen, work_hours: work });
      futureWarnEl.textContent = pred && pred.message ? ('⚠️ ' + pred.message) : '—';

      const sugg = window.Suggestions.getSuggestions(level);
      suggestionsEl.textContent = Array.isArray(sugg) ? sugg.join(' • ') : String(sugg || '—');

      const now = Date.now();
      if (now - lastHistoryWrite > 5000) {
        lastHistoryWrite = now;
        history.push({ ts: now, score: Math.round(score), level });
        history = history.slice(-10);
        saveHistory(history);
        updateTrendChart(history);
      }
    }

    /**
     * Single entry point for live stress recompute: reads context inputs + latest camera globals.
     * @param {boolean} fromInterval - when true, apply small eye jitter if face is tracked (demo motion).
     * @param {object|null} poseOverride - if set, use this head pose instead of lastCam.pose.
     */
    function updateStress(fromInterval, poseOverride){
      const sleep = parseFloat(sleepEl.value);
      const work = parseFloat(workEl.value);
      const screen = parseFloat(screenEl.value);

      let eye = Number(window.eyeStrain);
      let tension = Number(window.facialTension);
      if (!Number.isFinite(eye)) eye = 0;
      if (!Number.isFinite(tension)) tension = 0;

      const pose = poseOverride != null
        ? poseOverride
        : (lastCam && lastCam.pose ? lastCam.pose : { yaw: 0, pitch: 0, roll: 0 });

      if (window.StressCalculator && typeof window.StressCalculator.normalizeHeadPose === 'function') {
        window.headPoseScore = window.StressCalculator.normalizeHeadPose(pose);
      } else {
        window.headPoseScore = 0;
      }
      if (headMoveScoreEl) headMoveScoreEl.textContent = String(Math.round(window.headPoseScore));

      let eyeUse = eye;
      if (fromInterval && faceTxt && faceTxt.textContent === 'tracked') {
        eyeUse = clamp(eye + (Math.random() * 2 - 1), 0, 100);
      }

      const nowLog = performance.now();
      if (nowLog - lastStressLogTs > 900) {
        lastStressLogTs = nowLog;
        console.log('[stress]', {
          sleep: Number.isFinite(sleep) ? sleep : 0,
          work: Number.isFinite(work) ? work : 0,
          screen: Number.isFinite(screen) ? screen : 0,
          eye: eyeUse,
          tension,
          head: window.headPoseScore,
          pose,
        });
      }

      updateUnifiedScore({ eyeScore: eyeUse, tenseScore: tension, pose });
    }

    setInterval(function(){ updateStress(true); }, 1000);

    // Record a sample every ~2s when camera is active.
    let lastRecWrite = 0;
    function maybeRecord(){
      const now = Date.now();
      if (now - lastRecWrite < 2000) return;
      // Only record when camera is running and we have either live tracking or simulated mode.
      const camRunning = !!(video && video.srcObject);
      if (!camRunning) return;
      const mode = (simCamToggle && simCamToggle.checked) ? 'simulated' : (faceTxt && faceTxt.textContent === 'tracked' ? 'live' : null);
      if (!mode) return;

      const u = window.__lastUnified;
      if (!u || !Number.isFinite(u.score)) return;

      lastRecWrite = now;
      recordings.push({
        ts: now,
        eye: Math.round(u.eye || 0),
        tension: Math.round(u.tension || 0),
        head: Math.round(u.head || 0),
        typing_cpm: u.typing_cpm != null ? Math.round(u.typing_cpm) : null,
        typing_lat_ms: u.typing_lat_ms != null ? Math.round(u.typing_lat_ms) : null,
        typing_err: u.typing_err != null ? Number((u.typing_err).toFixed(4)) : null,
        score: Math.round(u.score),
        level: u.level || '',
        mode: mode,
      });
      recordings = recordings.slice(-300);
      saveRec(recordings);
      updateRecCount();
    }
    setInterval(maybeRecord, 500);

    // Initialize unified score immediately from context (camera signals start at 0).
    updateStress(false, { yaw: 0, pitch: 0, roll: 0 });

    function assertDeps(){
      const missing = [];
      if (typeof FaceMesh === 'undefined') missing.push('FaceMesh');
      if (typeof Camera === 'undefined') missing.push('Camera');
      if (typeof drawConnectors === 'undefined') missing.push('drawConnectors');
      if (typeof FACEMESH_TESSELATION === 'undefined') missing.push('FACEMESH_TESSELATION');
      if (missing.length){
        setStatus('Failed to load MediaPipe libs: ' + missing.join(', ') + '. Check your internet/CDN access.', true);
        return false;
      }
      return true;
    }

    const FACE_MESH_CDN = 'https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh@0.4.1633559619';
    let faceMesh = null;
    let faceMeshSendFailed = false;
    function initFaceMesh(){
      if (!assertDeps()) return null;
      // In the global (non-module) build, FaceMesh is the constructor.
      const fm = new FaceMesh({
        locateFile: (file) => `${FACE_MESH_CDN}/${file}`
      });
      fm.setOptions({
        maxNumFaces: 1,
        // Refined mode (478 pts) can trigger WASM "Assertion failed" in some browsers; 468 landmarks are enough for our scores.
        refineLandmarks: false,
        minDetectionConfidence: 0.5,
        minTrackingConfidence: 0.5
      });
      fm.onResults((results) => {
      const now = performance.now();
      const dt = now - lastTs;
      lastTs = now;
      const fps = dt > 0 ? 1000 / dt : 0;
      fpsSmooth = fpsSmooth ? lerp(fpsSmooth, fps, 0.12) : fps;
      fpsBadge.textContent = `FPS: ${Math.round(fpsSmooth)}`;

      overlay.width = video.videoWidth || overlay.width;
      overlay.height = video.videoHeight || overlay.height;
      ctx.clearRect(0,0,overlay.width,overlay.height);
      ctx.drawImage(results.image, 0, 0, overlay.width, overlay.height);

      const lm = results.multiFaceLandmarks && results.multiFaceLandmarks[0];
      if (!lm){
        faceTxt.textContent = 'not found';
        updateBars(0,0);
        yawEl.textContent = '--'; pitchEl.textContent='--'; rollEl.textContent='--';
        window.eyeStrain = 0;
        window.facialTension = 0;
        window.headPoseScore = 0;
        updateStress(false, { yaw: 0, pitch: 0, roll: 0 });
        return;
      }
      faceTxt.textContent = 'tracked';

      // Draw mesh/eyes for show
      if (showMesh){
        drawConnectors(ctx, lm, FACEMESH_TESSELATION, {color: 'rgba(0,229,255,0.18)', lineWidth: 1});
        drawConnectors(ctx, lm, FACEMESH_RIGHT_EYE, {color: 'rgba(124,58,237,0.55)', lineWidth: 2});
        drawConnectors(ctx, lm, FACEMESH_LEFT_EYE,  {color: 'rgba(124,58,237,0.55)', lineWidth: 2});
        drawConnectors(ctx, lm, FACEMESH_FACE_OVAL, {color: 'rgba(0,229,255,0.55)', lineWidth: 2});
      }

      // Eye openness ratio (EAR-ish)
      const leftR  = eyeRatio(lm, 159, 145, 33, 133);
      const rightR = eyeRatio(lm, 386, 374, 362, 263);
      const eyeR = (leftR + rightR) / 2;
      eyeOpennessHist.push(eyeR);
      if (eyeOpennessHist.length > maxHist) eyeOpennessHist.shift();

      // Blink heuristic: count crossings below a threshold from above
      const BLINK_TH = 0.19; // tuned for FaceMesh normalized coords
      const n = eyeOpennessHist.length;
      if (n >= 3){
        const a = eyeOpennessHist[n-3], b = eyeOpennessHist[n-2], c = eyeOpennessHist[n-1];
        if (a > BLINK_TH && b <= BLINK_TH && c > BLINK_TH){
          blinkCountWindow.push(now);
        }
      }
      // keep blinks in last 30s
      blinkCountWindow = blinkCountWindow.filter(t => (now - t) < 30000);
      const blinkPerMin = blinkCountWindow.length * 2;

      // Eye strain score: low openness + abnormal blink rate (too high or too low)
      const avgEye = eyeOpennessHist.reduce((s,x)=>s+x,0) / (eyeOpennessHist.length||1);
      // openness penalty: lower avgEye => higher strain
      const openScore = clamp((0.30 - avgEye) / 0.18, 0, 1) * 70;
      // blink penalty: typical 10-20/min. penalize outside [8..26]
      let blinkPenalty = 0;
      if (blinkPerMin < 8) blinkPenalty = clamp((8 - blinkPerMin)/8, 0, 1) * 30;
      else if (blinkPerMin > 26) blinkPenalty = clamp((blinkPerMin - 26)/18, 0, 1) * 30;
      const eyeScore = clamp(openScore + blinkPenalty, 0, 100);

      // Facial tension proxies:
      // brow distance (lower distance => "furrow") and lip press (lower mouth opening)
      const browL = lm[70], browR = lm[300];
      const browDist = dist(browL, browR);
      const mouthU = lm[13], mouthL = lm[14];
      const mouthOpen = dist(mouthU, mouthL);
      const faceScale = dist(lm[33], lm[263]) || 1e-6; // eye outer distance

      const browNorm = browDist / faceScale;
      const mouthNorm = mouthOpen / faceScale;

      const browTense = clamp((0.90 - browNorm) / 0.35, 0, 1) * 55;
      const lipPress  = clamp((0.040 - mouthNorm) / 0.030, 0, 1) * 45;
      const tenseScore = clamp(browTense + lipPress, 0, 100);

      // Head pose approx
      const pose = headPoseApprox(lm);
      yawEl.textContent = pose.yaw.toFixed(1);
      pitchEl.textContent = pose.pitch.toFixed(1);
      rollEl.textContent = pose.roll.toFixed(1);

      // Lighting label
      const luma = estimateLighting();
      lightTxt.textContent = labelLighting(luma);

      updateBars(eyeScore, tenseScore);
      window.eyeStrain = eyeScore;
      window.facialTension = tenseScore;
      updateStress(false, pose);

      // Add small HUD
      ctx.save();
      ctx.fillStyle = 'rgba(0,0,0,0.40)';
      ctx.strokeStyle = 'rgba(0,229,255,0.35)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.roundRect(14, 14, 260, 62, 12);
      ctx.fill(); ctx.stroke();
      ctx.fillStyle = 'rgba(230,238,252,0.92)';
      ctx.font = '13px ui-monospace, Menlo, Consolas, monospace';
      ctx.fillText(`eyeR(avg): ${avgEye.toFixed(3)}  blinks/min: ${Math.round(blinkPerMin)}`, 26, 40);
      ctx.fillText(`eyeScore: ${Math.round(eyeScore)}  tenseScore: ${Math.round(tenseScore)}`, 26, 60);
      ctx.restore();
      });
      return fm;
    }

    function setCameraPill(active, modeText){
      if (!camStatePill) return;
      if (active){
        camStatePill.textContent = 'Camera: ACTIVE' + (modeText ? (' • ' + modeText) : '');
        camStatePill.className = 'pill camOn';
      } else {
        camStatePill.textContent = 'Camera: OFF';
        camStatePill.className = 'pill camOff';
      }
    }

    function startSimulationLoop(){
      if (simTimer) clearInterval(simTimer);
      simTimer = setInterval(() => {
        // Gradual changes; blinkPhase adds occasional dips -> higher "strain" feel.
        const drift = () => (Math.random()*2-1);
        simState.blinkPhase = (simState.blinkPhase + 1) % 7;
        const blinkDip = (simState.blinkPhase === 0) ? 6 : 0; // blink moment
        simState.eye = clamp(simState.eye + drift()*2.2 + blinkDip*0.35, 5, 95);
        simState.tension = clamp(simState.tension + drift()*1.8, 5, 95);
        simState.pose = {
          yaw: clamp((simState.pose.yaw || 0) + drift()*1.8, -20, 20),
          pitch: clamp((simState.pose.pitch || 0) + drift()*1.6, -16, 16),
          roll: clamp((simState.pose.roll || 0) + drift()*1.2, -12, 12),
        };

        // Update UI fields that normally come from FaceMesh.
        faceTxt.textContent = 'simulated';
        yawEl.textContent = Number(simState.pose.yaw).toFixed(1);
        pitchEl.textContent = Number(simState.pose.pitch).toFixed(1);
        rollEl.textContent = Number(simState.pose.roll).toFixed(1);
        lightTxt.textContent = lightTxt.textContent === '--' ? 'ok' : lightTxt.textContent;

        updateBars(simState.eye, simState.tension);
        window.eyeStrain = simState.eye;
        window.facialTension = simState.tension;
        updateStress(false, simState.pose);
      }, 1500);
    }

    function stopSimulationLoop(){
      if (simTimer) clearInterval(simTimer);
      simTimer = null;
    }

    async function start(){
      try{
        startBtn.disabled = true;
        setStatus('Starting camera…', false);
        setCameraPill(true, 'loading');
        faceMesh = initFaceMesh();
        if (!faceMesh){
          startBtn.disabled = false;
          return;
        }

        setStatus('Requesting camera access…');
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia){
          setStatus('Camera not supported in this browser context (getUserMedia missing).', true);
          startBtn.disabled = false;
          return;
        }
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false
        });
        video.srcObject = stream;
        await video.play();
        overlay.width = video.videoWidth || 1280;
        overlay.height = video.videoHeight || 720;
        setStatus('Running FaceMesh…');
        faceMeshSendFailed = false;
        blinkCountWindow = [];
        eyeOpennessHist.length = 0;
        showMesh = true;
        toggleMeshBtn.disabled = false;
        stopBtn.disabled = false;

        camera = new Camera(video, {
          onFrame: async () => {
            if (!faceMesh || faceMeshSendFailed) return;
            if (!video.videoWidth || !video.videoHeight) return;
            try {
              await faceMesh.send({ image: video });
            } catch (e) {
              faceMeshSendFailed = true;
              const hint = (e && e.message) ? String(e.message) : String(e);
              setStatus('FaceMesh error (WASM). Context + typing stress still work. Try a hard refresh or Chrome/Edge. ' + hint, true);
              // If user wants demo simulation, keep the module alive.
              if (simCamToggle && simCamToggle.checked) startSimulationLoop();
            }
          },
          width: 1280,
          height: 720
        });
        camera.start();
        setCameraPill(true, (simCamToggle && simCamToggle.checked) ? 'simulated' : 'live');
        if (simCamToggle && simCamToggle.checked) startSimulationLoop();
      }catch(err){
        const msg = (err && (err.name || err.message)) ? (err.name + ': ' + (err.message || '')) : 'permission denied';
        setStatus('Camera error: ' + msg, true);
        setCameraPill(false);
        startBtn.disabled = false;
      }
    }

    function stop(){
      try{
        if (camera && camera.stop) camera.stop();
      }catch(e){}
      camera = null;
      faceMesh = null;
      faceMeshSendFailed = false;
      const s = video.srcObject;
      if (s && s.getTracks) s.getTracks().forEach(t => t.stop());
      video.srcObject = null;
      ctx.clearRect(0,0,overlay.width,overlay.height);
      setStatus('Stopped.');
      stopSimulationLoop();
      setCameraPill(false);
      startBtn.disabled = false;
      stopBtn.disabled = true;
      toggleMeshBtn.disabled = true;
      fpsBadge.textContent = 'FPS: --';
      lightTxt.textContent='--';
      faceTxt.textContent='--';
      eyeScoreEl.textContent='--';
      tenseScoreEl.textContent='--';
      eyeBar.style.width='0%';
      tenseBar.style.width='0%';
      yawEl.textContent='--';
      pitchEl.textContent='--';
      rollEl.textContent='--';
    }

    // Some environments swallow click events; attach multiple ways.
    startBtn.onclick = start;
    startBtn.addEventListener('click', start);
    startBtn.addEventListener('pointerdown', (e) => { e.preventDefault(); start(); });
    startBtn.addEventListener('touchstart', (e) => { e.preventDefault(); start(); }, { passive: false });
    stopBtn.addEventListener('click', stop);
    toggleMeshBtn.addEventListener('click', () => { showMesh = !showMesh; });
    if (simCamToggle){
      simCamToggle.addEventListener('change', () => {
        if (!video.srcObject) return;
        if (simCamToggle.checked){
          startSimulationLoop();
          setCameraPill(true, 'simulated');
        } else {
          stopSimulationLoop();
          setCameraPill(true, 'live');
        }
      });
    }

    [sleepEl, workEl, screenEl].forEach((x) => {
      ['input', 'change'].forEach((evt) => {
        x.addEventListener(evt, () => { updateStress(false); });
      });
    });

    // Safari/older chrome: roundRect polyfill guard
    if (!CanvasRenderingContext2D.prototype.roundRect){
      CanvasRenderingContext2D.prototype.roundRect = function(x,y,w,h,r){
        const rr = typeof r === 'number' ? {tl:r,tr:r,br:r,bl:r} : r;
        this.beginPath();
        this.moveTo(x+rr.tl, y);
        this.lineTo(x+w-rr.tr, y);
        this.quadraticCurveTo(x+w, y, x+w, y+rr.tr);
        this.lineTo(x+w, y+h-rr.br);
        this.quadraticCurveTo(x+w, y+h, x+w-rr.br, y+h);
        this.lineTo(x+rr.bl, y+h);
        this.quadraticCurveTo(x, y+h, x, y+h-rr.bl);
        this.lineTo(x, y+rr.tl);
        this.quadraticCurveTo(x, y, x+rr.tl, y);
        return this;
      };
    }
  })();
  </script>
</body>
</html>
"""

    return (
        html.replace("/*__CALC_JS__*/", calc_js)
        .replace("/*__CONTRIB_JS__*/", contrib_js)
        .replace("/*__KEYSTROKE_JS__*/", keystroke_js)
        .replace("/*__EXPL_JS__*/", expl_js)
        .replace("/*__PRED_JS__*/", pred_js)
        .replace("/*__SUGG_JS__*/", sugg_js)
        .replace("/*__TYPING_JS__*/", typing_js)
    )


def render_camera_stress_component(height: int = 980) -> None:
    # scrolling=True helps tall layouts receive focus/clicks inside the iframe (typing area).
    components.html(get_camera_stress_html(), height=height, scrolling=True)

