// Typing-based stress from keystroke dynamics (demo heuristic).
// Exposed as window.TypingStressCalculator
(function () {
  function mapLevelToScore(level) {
    const L = String(level || "").toUpperCase();
    if (L === "HIGH") return 90;
    if (L === "MEDIUM") return 60;
    return 30;
  }

  function evaluate(metrics) {
    const m = metrics || {};
    const chars = Number(m.charCount) || 0;
    const bs = Number(m.backspaceCount) || 0;
    const total = Number(m.totalStrokes) || chars + bs;
    const firstTs = m.firstTs;
    const lastTs = m.lastTs;
    const latencies = Array.isArray(m.latenciesMs) ? m.latenciesMs : [];

    if (total < 1 || firstTs == null || lastTs == null) {
      return {
        level: "LOW",
        stressScore: 30,
        typing_speed_cpm: 0,
        avg_latency_ms: 0,
        error_rate: 0,
        hasData: false,
      };
    }

    const elapsedMin = Math.max((lastTs - firstTs) / 60000, 1 / 60);
    const typing_speed_cpm = chars / elapsedMin;

    let avg_latency_ms = 0;
    if (latencies.length) {
      avg_latency_ms = latencies.reduce((a, b) => a + b, 0) / latencies.length;
    }

    const strokeTotal = Number(m.totalStrokes) || total;
    const error_rate = strokeTotal > 0 ? bs / strokeTotal : 0;

    let level = "LOW";
    // Incorporate latency + errors for realism: slower, hesitant typing with many corrections suggests stress.
    if ((typing_speed_cpm > 200 && error_rate > 0.15) || (avg_latency_ms > 220 && error_rate > 0.12)) {
      level = "HIGH";
    } else if (typing_speed_cpm > 150 || avg_latency_ms > 180) {
      level = "MEDIUM";
    } else {
      level = "LOW";
    }

    return {
      level,
      stressScore: mapLevelToScore(level),
      typing_speed_cpm,
      avg_latency_ms,
      error_rate,
      hasData: true,
    };
  }

  window.TypingStressCalculator = {
    evaluate,
    mapLevelToScore,
  };
})();
