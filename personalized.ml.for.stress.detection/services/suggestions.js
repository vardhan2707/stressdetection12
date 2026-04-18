// Smart suggestions based on stress level.
// Exposed as window.Suggestions
(function () {
  function getSuggestions(level) {
    const st = String(level || "").toUpperCase();
    if (st === "HIGH") {
      return ["Take a 10-minute break", "Reduce screen time", "Practice deep breathing"];
    }
    if (st === "MEDIUM") {
      return ["Take a short break", "Stretch or relax your eyes"];
    }
    return ["You're doing well. Maintain this routine"];
  }

  window.Suggestions = { getSuggestions };
})();

