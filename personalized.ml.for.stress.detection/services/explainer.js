// Explainable AI-like reasoning: compute weighted contributions and return top factors.
// Exposed as window.StressExplainer
(function () {
  function explain({ stress_level, score, contributions }) {
    const factors = [
      { factor: "Eye Strain", contribution: contributions.eye_strain },
      { factor: "Facial Tension", contribution: contributions.facial_tension },
      { factor: "Head Pose", contribution: contributions.head_pose },
      { factor: "Low Sleep", contribution: contributions.low_sleep },
      { factor: "Work Hours", contribution: contributions.work_hours },
      { factor: "Screen Time", contribution: contributions.screen_time },
    ]
      .map((x) => ({ ...x, contribution: Math.round(Number(x.contribution) || 0) }))
      .sort((a, b) => b.contribution - a.contribution)
      .slice(0, 3);

    return {
      stress: stress_level,
      score: Math.round(Number(score) || 0),
      reasons: factors,
    };
  }

  window.StressExplainer = { explain };
})();

