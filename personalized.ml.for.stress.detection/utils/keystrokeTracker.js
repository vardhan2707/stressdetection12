// Keystroke dynamics capture (privacy-preserving).
// Supports both textarea-scoped input tracking and global keydown/keyup tracking.
// Exposed as window.KeystrokeTracker
(function () {
  let charCount = 0;
  let backspaceCount = 0;
  let totalKeystrokes = 0;
  let keyTimestamps = [];

  // Idle detection: if no keys for 5s, pause (so CPM doesn't decay incorrectly)
  const IDLE_MS = 5000;
  let idleTimer = null;
  let paused = false;

  /** Last known textarea length — keeps paste / multi-codepoint edits consistent */
  let lastLen = 0;

  function armIdle() {
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      paused = true;
    }, IDLE_MS);
  }

  function resetSession() {
    charCount = 0;
    backspaceCount = 0;
    totalKeystrokes = 0;
    keyTimestamps = [];
    paused = false;
  }

  function reset(textareaEl) {
    resetSession();
    lastLen = textareaEl && textareaEl.value != null ? textareaEl.value.length : 0;
  }

  function onInput(ev) {
    const ta = ev.target;
    if (!ta || ta.tagName !== "TEXTAREA") return;

    const now = Date.now();
    if (paused) resetSession();
    keyTimestamps.push(now);
    armIdle();

    const v = ta.value;
    const it = ev.inputType || "";

    if (it === "deleteContentBackward" || it === "deleteContentForward") {
      backspaceCount += 1;
      totalKeystrokes += 1;
      lastLen = v.length;
      return;
    }

    if (
      it === "insertText" ||
      it === "insertCompositionText" ||
      it === "insertReplacementText"
    ) {
      const d = ev.data;
      if (d && d.length) charCount += d.length;
      else charCount += Math.max(0, v.length - lastLen);
      totalKeystrokes += 1;
      lastLen = v.length;
      return;
    }

    if (it === "insertFromPaste" || it === "insertFromDrop") {
      const add = Math.max(0, v.length - lastLen);
      if (add) charCount += add;
      totalKeystrokes += 1;
      lastLen = v.length;
      return;
    }

    const delta = v.length - lastLen;
    if (delta > 0) charCount += delta;
    else if (delta < 0) backspaceCount += 1;
    totalKeystrokes += 1;
    lastLen = v.length;
  }

  function isPrintableKey(ev) {
    if (!ev) return false;
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return false;
    const k = ev.key;
    return typeof k === "string" && k.length === 1;
  }

  function onKeyDownGlobal(ev) {
    const now = Date.now();
    if (paused) resetSession();
    keyTimestamps.push(now);
    armIdle();

    totalKeystrokes += 1;
    const k = ev.key;
    if (k === "Backspace" || k === "Delete") {
      backspaceCount += 1;
    } else if (isPrintableKey(ev)) {
      charCount += 1;
    }
  }

  function getMetrics() {
    const ts = keyTimestamps.slice();
    const latencies = [];
    for (let i = 1; i < ts.length; i++) {
      latencies.push(ts[i] - ts[i - 1]);
    }
    const firstTs = ts.length ? ts[0] : null;
    const lastTs = ts.length ? ts[ts.length - 1] : null;
    const totalStrokes = totalKeystrokes || (charCount + backspaceCount);
    return {
      charCount,
      backspaceCount,
      totalStrokes,
      keyTimestamps: ts,
      firstTs,
      lastTs,
      latenciesMs: latencies,
      paused,
    };
  }

  function attach(textareaEl) {
    if (!textareaEl) return;
    lastLen = textareaEl.value.length;
    textareaEl.addEventListener("input", onInput);
  }

  function attachGlobal() {
    document.addEventListener("keydown", onKeyDownGlobal, { capture: true });
    // keyup available if you want to extend (not required for current metrics)
    armIdle();
  }

  window.KeystrokeTracker = {
    reset,
    getMetrics,
    attach,
    attachGlobal,
  };
})();
