// Calculates per-factor contribution percentages (sum to 100).
// Exposed as window.ContributionCalculator
(function () {
  const WEIGHTS = {
    eye_strain: 0.25,
    facial_tension: 0.25,
    head_pose: 0.15,
    low_sleep: 0.15,
    work_hours: 0.10,
    screen_time: 0.10,
  };

  function clamp(x, a, b) {
    return Math.max(a, Math.min(b, x));
  }

  function normalizeHours(value, maxHours) {
    const v = Number(value);
    if (!Number.isFinite(v)) return 0;
    return clamp((v / maxHours) * 100, 0, 100);
  }

  function normalizeSleepInverse(sleepHours) {
    const s = Number(sleepHours);
    if (!Number.isFinite(s)) return 0;
    return clamp(((10 - s) / 10) * 100, 0, 100);
  }

  function normalizeHeadPose({ yaw, pitch, roll }) {
    const y = Math.abs(Number(yaw) || 0);
    const p = Math.abs(Number(pitch) || 0);
    const r = Math.abs(Number(roll) || 0);
    const yawN = clamp(y / 45, 0, 1);
    const pitchN = clamp(p / 35, 0, 1);
    const rollN = clamp(r / 30, 0, 1);
    return clamp((yawN * 0.5 + pitchN * 0.35 + rollN * 0.15) * 100, 0, 100);
  }

  function computeNormalized({ eye_strain_score, facial_tension_score, head_pose, sleep_hours, work_hours, screen_time }) {
    return {
      eye_strain: clamp(Number(eye_strain_score) || 0, 0, 100),
      facial_tension: clamp(Number(facial_tension_score) || 0, 0, 100),
      head_pose: normalizeHeadPose(head_pose || {}),
      low_sleep: normalizeSleepInverse(sleep_hours),
      work_hours: normalizeHours(work_hours, 12),
      screen_time: normalizeHours(screen_time, 12),
    };
  }

  function contributionsPercent(inputs) {
    const n = computeNormalized(inputs);
    const parts = Object.entries(WEIGHTS).map(([k, w]) => ({
      key: k,
      weight: w,
      weightedValue: w * (Number(n[k]) || 0),
    }));
    const denom = parts.reduce((s, p) => s + p.weightedValue, 0) || 1;
    const pct = parts
      .map((p) => ({
        key: p.key,
        value: (p.weightedValue / denom) * 100,
      }))
      .map((p) => ({ ...p, value: Math.round(p.value) }));

    // Fix rounding drift to sum exactly 100
    const sum = pct.reduce((s, p) => s + p.value, 0);
    if (sum !== 100) {
      const sorted = [...pct].sort((a, b) => b.value - a.value);
      sorted[0].value += 100 - sum;
      // put back
      const map = new Map(sorted.map((x) => [x.key, x.value]));
      pct.forEach((p) => (p.value = map.get(p.key)));
    }

    const label = {
      eye_strain: "Eye Strain",
      facial_tension: "Facial Tension",
      head_pose: "Head Pose",
      low_sleep: "Low Sleep",
      work_hours: "Work Hours",
      screen_time: "Screen Time",
    };

    return pct
      .map((p) => ({ factor: label[p.key] || p.key, value: p.value, key: p.key }))
      .sort((a, b) => b.value - a.value);
  }

  window.ContributionCalculator = {
    WEIGHTS,
    computeNormalized,
    contributionsPercent,
  };
})();

