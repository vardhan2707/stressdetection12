import crypto from "crypto";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import axios from "axios";

import { predictStressLevel } from "../services/stressPredictor.js";

const __filename_ctrl = fileURLToPath(import.meta.url);
const __dirname_ctrl = path.dirname(__filename_ctrl);
// Project root = parent of backend/
const PROJECT_ROOT = path.resolve(__dirname_ctrl, "..", "..");
const TOKEN_FILE = path.join(PROJECT_ROOT, "google_fit_token.json");

const GOOGLE_SCOPES = [
  "https://www.googleapis.com/auth/fitness.heart_rate.read",
  "https://www.googleapis.com/auth/fitness.activity.read",
  "https://www.googleapis.com/auth/fitness.sleep.read",
  "openid",
  "email",
  "profile",
];

function readTokenFile() {
  try {
    if (!fs.existsSync(TOKEN_FILE)) return null;
    const raw = fs.readFileSync(TOKEN_FILE, "utf-8");
    const data = JSON.parse(raw);
    if (!data || (!data.token && !data.access_token)) return null;
    return data;
  } catch {
    return null;
  }
}

function writeTokenFile(tokens, email) {
  try {
    const existing = readTokenFile() || {};
    const payload = {
      token: tokens.access_token || existing.token,
      access_token: tokens.access_token || existing.access_token,
      refresh_token: tokens.refresh_token || existing.refresh_token || null,
      token_uri: "https://oauth2.googleapis.com/token",
      client_id: process.env.GOOGLE_CLIENT_ID || existing.client_id || null,
      client_secret: process.env.GOOGLE_CLIENT_SECRET || existing.client_secret || null,
      scopes: existing.scopes || GOOGLE_SCOPES,
      expiry: tokens.expires_in
        ? new Date(Date.now() + Number(tokens.expires_in) * 1000).toISOString()
        : existing.expiry || null,
      obtained_at: Date.now(),
      email: email || existing.email || null,
    };
    fs.writeFileSync(TOKEN_FILE, JSON.stringify(payload, null, 2), "utf-8");
    return payload;
  } catch {
    return null;
  }
}

function deleteTokenFile() {
  try {
    if (fs.existsSync(TOKEN_FILE)) fs.unlinkSync(TOKEN_FILE);
    return true;
  } catch {
    return false;
  }
}

async function fetchGoogleUserEmail(accessToken) {
  try {
    const resp = await axios.get("https://www.googleapis.com/oauth2/v2/userinfo", {
      headers: { Authorization: `Bearer ${accessToken}` },
      timeout: 5000,
    });
    return resp?.data?.email || null;
  } catch {
    return null;
  }
}

function clamp(x, a, b) {
  return Math.max(a, Math.min(b, x));
}

const simState = {
  heart_rate: 82,
  hrv: 48,
  scl: 6.2,
};

function simulateData() {
  // Stateful simulator: gradual changes, HRV inversely correlated with HR, SCL rises with stress.
  const drift = () => (Math.random() * 2 - 1);

  const hr = clamp(simState.heart_rate + drift() * 2.2, 65, 110);

  const hrvTarget = clamp(90 - (hr - 60) + drift() * 4, 20, 80);
  const hrv = clamp(simState.hrv * 0.65 + hrvTarget * 0.35, 20, 80);

  const stressFactor = clamp((hr - 70) / 40, 0, 1);
  const sclTarget = clamp(3 + stressFactor * 10 + drift() * 0.6, 2, 20);
  const scl = clamp(simState.scl * 0.75 + sclTarget * 0.25, 2, 20);

  simState.heart_rate = hr;
  simState.hrv = hrv;
  simState.scl = scl;

  return {
    heart_rate: Math.round(hr),
    hrv: Math.round(hrv),
    scl: Number(scl.toFixed(2)),
    source: "simulator",
  };
}

function deriveHrvSclFromHr(heart_rate) {
  const hr = Number(heart_rate);
  if (!Number.isFinite(hr)) return { hrv: null, scl: null };

  // Best-effort: Google Fit may not provide HRV/SCL; derive stable demo values from HR.
  // Higher HR -> typically lower HRV and higher SCL.
  const noise = () => (Math.random() * 2 - 1);
  const hrv = clamp(Math.round(110 - hr + noise() * 6), 20, 80);
  const scl = clamp(2 + (hr - 60) / 4 + noise() * 1.2, 2, 20);
  return { hrv, scl: Number(scl.toFixed(2)) };
}

function assertEnv(name) {
  const v = process.env[name];
  if (!v) {
    const err = new Error(`Missing environment variable: ${name}`);
    err.statusCode = 500;
    throw err;
  }
  return v;
}

function baseUrl(req) {
  return process.env.PUBLIC_BASE_URL || `${req.protocol}://${req.get("host")}`;
}

function makeState() {
  return crypto.randomBytes(18).toString("hex");
}

// ---------------- Fitbit ----------------

export async function authFitbit(req, res, next) {
  try {
    const clientId = assertEnv("FITBIT_CLIENT_ID");
    const redirectUri = `${baseUrl(req)}/callback/fitbit`;
    const scope = ["heartrate", "sleep", "activity"].join(" ");
    const state = makeState();

    req.session.fitbit_oauth_state = state;

    const url = new URL("https://www.fitbit.com/oauth2/authorize");
    url.searchParams.set("response_type", "code");
    url.searchParams.set("client_id", clientId);
    url.searchParams.set("redirect_uri", redirectUri);
    url.searchParams.set("scope", scope);
    url.searchParams.set("state", state);

    return res.redirect(url.toString());
  } catch (e) {
    return next(e);
  }
}

export async function callbackFitbit(req, res, next) {
  try {
    const code = req.query.code;
    const state = req.query.state;
    if (!code) return res.status(400).send("Missing code");
    if (!state || state !== req.session.fitbit_oauth_state) {
      return res.status(400).send("Invalid OAuth state");
    }

    const clientId = assertEnv("FITBIT_CLIENT_ID");
    const clientSecret = assertEnv("FITBIT_CLIENT_SECRET");
    const redirectUri = `${baseUrl(req)}/callback/fitbit`;

    const basic = Buffer.from(`${clientId}:${clientSecret}`).toString("base64");

    const tokenResp = await axios.post(
      "https://api.fitbit.com/oauth2/token",
      new URLSearchParams({
        grant_type: "authorization_code",
        code: String(code),
        redirect_uri: redirectUri,
      }).toString(),
      {
        headers: {
          Authorization: `Basic ${basic}`,
          "Content-Type": "application/x-www-form-urlencoded",
        },
      },
    );

    req.session.fitbit_tokens = {
      access_token: tokenResp.data.access_token,
      refresh_token: tokenResp.data.refresh_token,
      expires_in: tokenResp.data.expires_in,
      obtained_at: Date.now(),
      user_id: tokenResp.data.user_id,
    };

    // Return to UI (or just show success)
    return res.redirect(process.env.FRONTEND_REDIRECT_URL || "/");
  } catch (e) {
    return next(e);
  }
}

async function fitbitGet(req, path) {
  const tok = req.session.fitbit_tokens?.access_token;
  if (!tok) {
    const err = new Error("Fitbit not connected. Visit /auth/fitbit first.");
    err.statusCode = 401;
    throw err;
  }
  const resp = await axios.get(`https://api.fitbit.com/${path}`, {
    headers: { Authorization: `Bearer ${tok}` },
  });
  return resp.data;
}

export async function getFitbitData(req, res, next) {
  try {
    const date = new Date().toISOString().slice(0, 10);

    // Steps
    const stepsJson = await fitbitGet(req, `1/user/-/activities/date/${date}.json`);
    const steps = Number(stepsJson?.summary?.steps ?? 0);

    // Heart rate: use daily summary restingHR if present else last intraday value
    const hrJson = await fitbitGet(req, `1/user/-/activities/heart/date/${date}/1d.json`);
    const resting = hrJson?.["activities-heart"]?.[0]?.value?.restingHeartRate;
    let heart_rate = Number(resting);

    if (!Number.isFinite(heart_rate)) {
      const intraday = await fitbitGet(req, `1/user/-/activities/heart/date/${date}/1d/1min.json`);
      const ds = intraday?.["activities-heart-intraday"]?.dataset ?? [];
      const last = ds.length ? ds[ds.length - 1] : null;
      heart_rate = last ? Number(last.value) : NaN;
    }

    // Sleep: total minutes asleep from last sleep log today (may be empty if not synced)
    const sleepJson = await fitbitGet(req, `1.2/user/-/sleep/date/${date}.json`);
    const sleeps = sleepJson?.sleep ?? [];
    const lastSleep = sleeps.length ? sleeps[0] : null;
    const minutesAsleep = Number(lastSleep?.minutesAsleep ?? NaN);
    const sleep_hours = Number.isFinite(minutesAsleep) ? minutesAsleep / 60 : NaN;

    return res.json({
      heart_rate: Number.isFinite(heart_rate) ? Math.round(heart_rate) : null,
      sleep_hours: Number.isFinite(sleep_hours) ? Number(sleep_hours.toFixed(2)) : null,
      steps: Number.isFinite(steps) ? steps : 0,
    });
  } catch (e) {
    return next(e);
  }
}

// ---------------- Google Fit ----------------

export async function authGoogleFit(req, res, next) {
  try {
    const clientId = assertEnv("GOOGLE_CLIENT_ID");
    const redirectUri = `${baseUrl(req)}/callback`;
    const state = makeState();
    req.session.google_oauth_state = state;

    const scope = GOOGLE_SCOPES.join(" ");

    const url = new URL("https://accounts.google.com/o/oauth2/v2/auth");
    url.searchParams.set("client_id", clientId);
    url.searchParams.set("redirect_uri", redirectUri);
    url.searchParams.set("response_type", "code");
    url.searchParams.set("scope", scope);
    url.searchParams.set("access_type", "offline");
    url.searchParams.set("prompt", "consent");
    url.searchParams.set("include_granted_scopes", "true");
    url.searchParams.set("state", state);

    return res.redirect(url.toString());
  } catch (e) {
    return next(e);
  }
}

function renderCallbackPage({ ok, email, error, frontend }) {
  const title = ok ? "Smartwatch Connected" : "Connection Failed";
  const color = ok ? "#22c55e" : "#ef4444";
  const icon = ok ? "🟢" : "🔴";
  const msg = ok
    ? `Connected to Google Fit${email ? ` as <b>${email}</b>` : ""}. You can close this tab and return to the app.`
    : `Could not connect to Google Fit.<br/><span style="color:#fca5a5;font-size:13px;">${error || "Unknown error"}</span>`;
  const redirect = frontend ? `<p style="margin-top:18px;"><a href="${frontend}" style="color:#93c5fd;">Return to app</a></p>` : "";
  return `<!doctype html>
<html><head><meta charset="utf-8"><title>${title}</title>
<style>
  body{font-family:-apple-system,Segoe UI,Roboto,Arial;background:#0b1220;color:#e8eefc;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;}
  .card{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.1);padding:28px 32px;border-radius:14px;max-width:480px;text-align:center;}
  h1{margin:6px 0 10px;color:${color};font-size:20px;}
  p{color:rgba(232,238,252,0.85);line-height:1.45;margin:6px 0;}
</style></head>
<body><div class="card"><div style="font-size:38px;">${icon}</div><h1>${title}</h1><p>${msg}</p>${redirect}</div></body></html>`;
}

export async function callbackGoogleFit(req, res, next) {
  try {
    const code = req.query.code;
    const state = req.query.state;
    const errQ = req.query.error;
    const frontend = process.env.FRONTEND_REDIRECT_URL || null;

    if (errQ) {
      return res.status(400).send(renderCallbackPage({ ok: false, error: String(errQ), frontend }));
    }
    if (!code) {
      return res.status(400).send(renderCallbackPage({ ok: false, error: "Missing code", frontend }));
    }
    if (!state || state !== req.session.google_oauth_state) {
      return res.status(400).send(renderCallbackPage({ ok: false, error: "Invalid OAuth state", frontend }));
    }

    const clientId = assertEnv("GOOGLE_CLIENT_ID");
    const clientSecret = assertEnv("GOOGLE_CLIENT_SECRET");
    const redirectUri = `${baseUrl(req)}/callback`;

    const tokenResp = await axios.post(
      "https://oauth2.googleapis.com/token",
      {
        code: String(code),
        client_id: clientId,
        client_secret: clientSecret,
        redirect_uri: redirectUri,
        grant_type: "authorization_code",
      },
      { headers: { "Content-Type": "application/json" } },
    );

    const tokens = {
      access_token: tokenResp.data.access_token,
      refresh_token: tokenResp.data.refresh_token,
      expires_in: tokenResp.data.expires_in,
      obtained_at: Date.now(),
    };
    req.session.google_tokens = tokens;

    const email = await fetchGoogleUserEmail(tokens.access_token);
    if (email) req.session.google_email = email;

    writeTokenFile(tokens, email);

    if (frontend) {
      return res.redirect(frontend);
    }
    return res.status(200).send(renderCallbackPage({ ok: true, email, frontend }));
  } catch (e) {
    const msg = e?.response?.data?.error_description || e?.response?.data?.error || e?.message || String(e);
    return res
      .status(500)
      .send(renderCallbackPage({ ok: false, error: msg, frontend: process.env.FRONTEND_REDIRECT_URL || null }));
  }
}

export async function connectionStatus(_req, res) {
  try {
    const file = readTokenFile();
    if (!file || !file.access_token) {
      return res.json({ connected: false, email: null, source: null });
    }
    const expiry = file.expiry ? new Date(file.expiry).getTime() : null;
    const expired = expiry ? Date.now() > expiry : false;
    return res.json({
      connected: !expired || Boolean(file.refresh_token),
      email: file.email || null,
      source: "google_fit",
      expired,
      has_refresh_token: Boolean(file.refresh_token),
    });
  } catch (e) {
    return res.status(500).json({ connected: false, error: e?.message || String(e) });
  }
}

export async function disconnectGoogleFit(req, res) {
  try {
    if (req.session) {
      delete req.session.google_tokens;
      delete req.session.google_email;
    }
    const removed = deleteTokenFile();
    return res.json({ ok: true, removed });
  } catch (e) {
    return res.status(500).json({ ok: false, error: e?.message || String(e) });
  }
}

export async function getHeartRateOnly(req, res, next) {
  try {
    const data = await new Promise((resolve, reject) => {
      const _res = { json: (obj) => resolve(obj) };
      getGoogleFitData(req, _res, reject);
    });
    const heart_rate = data?.heart_rate;
    if (heart_rate == null) {
      return res.status(404).json({
        error: "⚠ No recent heart rate data found. Please sync your watch.",
        connected: true,
        heart_rate: null,
      });
    }
    const derived = deriveHrvSclFromHr(heart_rate);
    return res.json({
      heart_rate,
      hrv: derived.hrv,
      scl: derived.scl,
      source: "google_fit",
      mode: "smartwatch",
    });
  } catch (e) {
    const code = e?.statusCode === 401 ? 401 : 500;
    return res.status(code).json({
      error: code === 401 ? "Smartwatch not connected. Please connect first." : e?.message || String(e),
      connected: code !== 401,
    });
  }
}

async function googleRefreshIfNeeded(req) {
  let tok = req.session?.google_tokens;
  // Hydrate from token file if session is empty (cross-process / new server restart).
  if (!tok?.access_token) {
    const file = readTokenFile();
    if (file && (file.access_token || file.token)) {
      tok = {
        access_token: file.access_token || file.token,
        refresh_token: file.refresh_token || null,
        expires_in: 3600,
        obtained_at: file.obtained_at || (Date.now() - 3600_000),
      };
      if (req.session) req.session.google_tokens = tok;
    }
  }

  if (!tok?.access_token) {
    const err = new Error("Google Fit not connected. Visit /authorize first.");
    err.statusCode = 401;
    throw err;
  }
  const expiresAt = Number(tok.obtained_at) + Number(tok.expires_in) * 1000 - 60_000;
  if (Number.isFinite(expiresAt) && Date.now() < expiresAt) return tok.access_token;
  if (!tok.refresh_token) return tok.access_token;

  const clientId = assertEnv("GOOGLE_CLIENT_ID");
  const clientSecret = assertEnv("GOOGLE_CLIENT_SECRET");
  const refreshResp = await axios.post(
    "https://oauth2.googleapis.com/token",
    {
      client_id: clientId,
      client_secret: clientSecret,
      refresh_token: tok.refresh_token,
      grant_type: "refresh_token",
    },
    { headers: { "Content-Type": "application/json" } },
  );
  const updated = {
    ...tok,
    access_token: refreshResp.data.access_token,
    expires_in: refreshResp.data.expires_in,
    obtained_at: Date.now(),
  };
  if (req.session) req.session.google_tokens = updated;
  writeTokenFile(updated, req.session?.google_email || null);
  return updated.access_token;
}

async function googleFitAggregate(accessToken, body) {
  const resp = await axios.post("https://www.googleapis.com/fitness/v1/users/me/dataset:aggregate", body, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  return resp.data;
}

function extractNewestNumericPoint(aggJson) {
  let best = null; // {tsMs, value}
  for (const bucket of aggJson?.bucket || []) {
    const endMs = bucket?.endTimeMillis ? Number(bucket.endTimeMillis) : NaN;
    for (const ds of bucket?.dataset || []) {
      for (const pt of ds?.point || []) {
        const v = pt?.value?.[0];
        const n =
          typeof v?.fpVal === "number" ? v.fpVal : typeof v?.intVal === "number" ? v.intVal : Number(v?.fpVal ?? v?.intVal);
        if (!Number.isFinite(n)) continue;
        const tsMs = Number.isFinite(endMs) ? endMs : Number(pt?.endTimeNanos ? Number(pt.endTimeNanos) / 1e6 : NaN);
        if (!Number.isFinite(tsMs)) continue;
        if (!best || tsMs > best.tsMs) best = { tsMs, value: n };
      }
    }
  }
  return best;
}

export async function getGoogleFitData(req, res, next) {
  try {
    const accessToken = await googleRefreshIfNeeded(req);
    const endMs = Date.now();
    const startMs = endMs - 24 * 60 * 60 * 1000;

    // Heart rate (bpm)
    const hrAgg = await googleFitAggregate(accessToken, {
      aggregateBy: [{ dataTypeName: "com.google.heart_rate.bpm" }],
      bucketByTime: { durationMillis: 15 * 60 * 1000 },
      startTimeMillis: startMs,
      endTimeMillis: endMs,
    });
    const hrBest = extractNewestNumericPoint(hrAgg);
    const heart_rate = hrBest && hrBest.value >= 20 && hrBest.value <= 250 ? Math.round(hrBest.value) : null;

    // Steps (delta) - sum across last 24h
    const stepsAgg = await googleFitAggregate(accessToken, {
      aggregateBy: [{ dataTypeName: "com.google.step_count.delta" }],
      bucketByTime: { durationMillis: 24 * 60 * 60 * 1000 },
      startTimeMillis: startMs,
      endTimeMillis: endMs,
    });
    const stepsBest = extractNewestNumericPoint(stepsAgg);
    const steps = stepsBest && stepsBest.value >= 0 ? Math.round(stepsBest.value) : 0;

    // Sleep (if available): Google Fit sleep segment is not always enabled; return null if missing
    // We attempt aggregate of sleep segments duration using com.google.sleep.segment
    let sleep_hours = null;
    try {
      const sleepAgg = await googleFitAggregate(accessToken, {
        aggregateBy: [{ dataTypeName: "com.google.sleep.segment" }],
        bucketByTime: { durationMillis: 24 * 60 * 60 * 1000 },
        startTimeMillis: startMs,
        endTimeMillis: endMs,
      });
      // For sleep segments, points may not have numeric values; skip if unavailable.
      // Many accounts require additional data sources; keep this best-effort.
      const sleepPoint = extractNewestNumericPoint(sleepAgg);
      if (sleepPoint && Number.isFinite(sleepPoint.value) && sleepPoint.value > 0) {
        // Some datasets encode duration in milliseconds; guard unrealistic values
        const hours = sleepPoint.value > 1000 ? sleepPoint.value / (1000 * 60 * 60) : sleepPoint.value;
        if (hours > 0 && hours < 24) sleep_hours = Number(hours.toFixed(2));
      }
    } catch {
      sleep_hours = null;
    }

    return res.json({ heart_rate, sleep_hours, steps });
  } catch (e) {
    return next(e);
  }
}

// ---------------- CSV fallback ----------------

function parseCsv(text) {
  // Minimal CSV parser: expects header row, comma-separated, no quoted commas.
  const lines = text.split(/\r?\n/).filter(Boolean);
  if (lines.length < 2) return [];
  const headers = lines[0].split(",").map((h) => h.trim().toLowerCase());
  const rows = [];
  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(",").map((c) => c.trim());
    const row = {};
    headers.forEach((h, idx) => {
      row[h] = cols[idx];
    });
    rows.push(row);
  }
  return rows;
}

export async function uploadCsvFallback(req, res, next) {
  try {
    if (!req.file?.buffer) return res.status(400).json({ error: "Missing file" });
    const text = req.file.buffer.toString("utf-8");
    const rows = parseCsv(text);
    if (!rows.length) return res.status(400).json({ error: "Empty CSV" });

    // Accept common column names
    const pickNum = (row, keys) => {
      for (const k of keys) {
        const v = row[k];
        const n = Number(v);
        if (Number.isFinite(n)) return n;
      }
      return NaN;
    };

    const last = rows[rows.length - 1];
    const heart_rate = pickNum(last, ["heart_rate", "hr", "bpm"]);
    const sleep_hours = pickNum(last, ["sleep_hours", "sleep", "sleep_hrs", "sleephours"]);
    const steps = pickNum(last, ["steps", "step_count", "stepcount"]);

    const payload = {
      heart_rate: Number.isFinite(heart_rate) ? Math.round(heart_rate) : null,
      sleep_hours: Number.isFinite(sleep_hours) ? Number(sleep_hours.toFixed(2)) : null,
      steps: Number.isFinite(steps) ? Math.round(steps) : 0,
    };

    // Store last successful CSV payload in session for /api/wearable-data fallback
    req.session.csv_last_payload = payload;

    return res.json(payload);
  } catch (e) {
    return next(e);
  }
}

export async function getWearableData(req, res, next) {
  try {
    // Prefer Fitbit, then Google Fit, then last CSV upload.
    try {
      const fitbitRes = await new Promise((resolve, reject) => {
        // Reuse existing handler but capture JSON
        const _res = {
          json: (obj) => resolve(obj),
        };
        getFitbitData(req, _res, reject);
      });
      return res.json({ ...fitbitRes, source: "fitbit" });
    } catch {
      // ignore
    }

    try {
      const googleRes = await new Promise((resolve, reject) => {
        const _res = { json: (obj) => resolve(obj) };
        getGoogleFitData(req, _res, reject);
      });
      return res.json({ ...googleRes, source: "google_fit" });
    } catch {
      // ignore
    }

    const csv = req.session.csv_last_payload;
    if (csv) {
      return res.json({ ...csv, source: "csv" });
    }

    return res.status(404).json({
      error: "No wearable data available. Connect Fitbit/Google Fit or upload a CSV first.",
    });
  } catch (e) {
    return next(e);
  }
}

// ---------------- Hybrid get-data (explicit mode: smartwatch vs simulator — no silent fallback) ----------------

export async function getHybridData(req, res, next) {
  try {
    const qMode = String(req.query.mode || "").toLowerCase();
    const useSimulatorLegacy =
      String(req.query.simulator || "").toLowerCase() === "1" ||
      String(req.query.simulator || "").toLowerCase() === "true";
    const useSimulator = qMode === "simulator" || useSimulatorLegacy;
    const useSmartwatch = qMode === "smartwatch" || (!qMode && !useSimulatorLegacy);

    if (useSimulator) {
      const out = simulateData();
      return res.json({ ...out, mode: "simulator", source: "simulator" });
    }

    if (useSmartwatch) {
      try {
        const googleRes = await new Promise((resolve, reject) => {
          const _res = { json: (obj) => resolve(obj) };
          getGoogleFitData(req, _res, reject);
        });

        const heart_rate = googleRes?.heart_rate;
        if (heart_rate == null) {
          return res.status(404).json({
            error:
              "No heart rate data from Google Fit. Connect OAuth, sync your device, or choose Simulator mode.",
            mode: "smartwatch",
            source: null,
          });
        }

        const derived = deriveHrvSclFromHr(heart_rate);
        return res.json({
          heart_rate,
          hrv: derived.hrv,
          scl: derived.scl,
          source: "google_fit",
          mode: "smartwatch",
        });
      } catch (e) {
        const msg = e && e.message ? String(e.message) : String(e);
        const code = e && e.statusCode ? Number(e.statusCode) : 503;
        return res.status(Number.isFinite(code) && code >= 400 ? code : 503).json({
          error: msg,
          mode: "smartwatch",
          source: null,
        });
      }
    }

    return res.status(400).json({
      error: "Invalid mode. Use ?mode=smartwatch or ?mode=simulator (or ?simulator=1 for simulator).",
    });
  } catch (e) {
    return next(e);
  }
}

// ---------------- Stress prediction ----------------

export async function predictStress(req, res, next) {
  try {
    const { heart_rate, sleep_hours, steps } = req.body || {};
    const out = predictStressLevel({ heart_rate, sleep_hours, steps });
    return res.json(out);
  } catch (e) {
    return next(e);
  }
}

