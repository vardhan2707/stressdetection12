// Simple future-stress predictor (rules) for next few hours.
// Exposed as window.StressPredictor
(function () {
  function predictFuture({ current_level, screen_time }) {
    const stress = String(current_level || "").toUpperCase();
    const scr = Number(screen_time);
    const work = Number(arguments[0]?.work_hours);

    let future = "LOW";
    if (
      stress === "HIGH" ||
      (stress === "MEDIUM" && Number.isFinite(scr) && scr > 6 && Number.isFinite(work) && work > 7)
    ) {
      future = "HIGH";
    } else if (stress === "MEDIUM") {
      future = "MEDIUM";
    } else {
      future = "LOW";
    }

    return {
      future_stress: future,
      message: `You may experience ${future} stress in the next few hours`,
    };
  }

  window.StressPredictor = { predictFuture };
})();

