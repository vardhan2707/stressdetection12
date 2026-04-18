// Unified stress score calculator (0-100) for multimodal + context inputs.
// Exposed as window.StressCalculator for easy embedding in Streamlit HTML components.
(function () {
  function clamp(x, a, b) {
    return Math.max(a, Math.min(b, x));
  }

  function normalizeHours(value, maxHours) {
    const v = Number(value);
    if (!Number.isFinite(v)) return 0;
    return clamp((v / maxHours) * 100, 0, 100);
  }

  function normalizeSleepHours(sleepHours) {
    const s = Number(sleepHours);
    if (!Number.isFinite(s)) return 0;
    // Formula uses (10 - sleep_hours). Normalize that term onto 0..100 where 10->0 and 0->100.
    return clamp(((10 - s) / 10) * 100, 0, 100);
  }

  function normalizeHeadPose({ yaw, pitch, roll }) {
    // Convert yaw/pitch/roll degrees into a 0-100 “instability” score.
    // We scale by the same clamp ranges used by the FaceMesh approximation.
    const y = Math.abs(Number(yaw) || 0);
    const p = Math.abs(Number(pitch) || 0);
    const r = Math.abs(Number(roll) || 0);

    const yawN = clamp(y / 45, 0, 1);
    const pitchN = clamp(p / 35, 0, 1);
    const rollN = clamp(r / 30, 0, 1);

    // Emphasize yaw/pitch more than roll.
    return clamp((yawN * 0.5 + pitchN * 0.35 + rollN * 0.15) * 100, 0, 100);
  }

  function calculate(inputs) {
    const eye = clamp(Number(inputs.eye_strain_score) || 0, 0, 100);
    const tension = clamp(Number(inputs.facial_tension_score) || 0, 0, 100);
    const headPose = normalizeHeadPose(inputs.head_pose || {});

    const sleepTerm = normalizeSleepHours(inputs.sleep_hours);
    const workTerm = normalizeHours(inputs.work_hours, 12);
    const screenTerm = normalizeHours(inputs.screen_time, 12);

    const score =
      0.25 * eye +
      0.25 * tension +
      0.15 * headPose +
      0.15 * sleepTerm +
      0.1 * workTerm +
      0.1 * screenTerm;

    return {
      score: clamp(score, 0, 100),
      normalized: {
        eye_strain: eye,
        facial_tension: tension,
        head_pose: headPose,
        low_sleep: sleepTerm,
        work_hours: workTerm,
        screen_time: screenTerm,
      },
    };
  }

  function classify(score) {
    const s = Number(score) || 0;
    if (s <= 40) return "LOW";
    if (s <= 70) return "MEDIUM";
    return "HIGH";
  }

  window.StressCalculator = {
    calculate,
    classify,
    normalizeHeadPose,
  };
})();

