# Wearable API (Fitbit + Google Fit + CSV fallback)

This is a **new, separate** Node/Express service added to the repo. It does not modify your existing Streamlit/ML logic.

## What it provides

- Fitbit OAuth + data fetch
  - `GET /auth/fitbit`
  - `GET /callback/fitbit`
  - `GET /api/fitbit-data` → `{ heart_rate, sleep_hours, steps }`
- Google Fit OAuth + data fetch
  - `GET /auth/google-fit`
  - `GET /callback/google-fit`
  - `GET /api/google-fit-data` → `{ heart_rate, sleep_hours, steps }` (sleep is best-effort)
- CSV fallback (NoiseFit exports)
  - `POST /api/csv-data` (multipart form-data, field name: `file`)
- Stress prediction (rule-based)
  - `POST /api/predict-stress` with `{ heart_rate, sleep_hours, steps }` → `{ stress_level }`
- Minimal UI (Apple-style)
  - `GET /` serves `backend/public/index.html`

## Setup

1) Copy env template:

- Copy `backend/.env.example` → `backend/.env`

2) Fill in credentials:

### Fitbit

Set:
- `FITBIT_CLIENT_ID`
- `FITBIT_CLIENT_SECRET`

In your Fitbit app settings, set **Redirect URI** to:
- `http://localhost:3001/callback/fitbit`

Scopes used: `heartrate sleep activity`

### Google Fit

Set:
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`

In Google Cloud Console OAuth client settings, set **Authorized redirect URI**:
- `http://localhost:3001/callback/google-fit`

## Run

From repo root:

```powershell
cd "C:\Users\Lenovo\Desktop\csvxcvsc"
npm install
npm run backend
```

Open:
- `http://localhost:3001`

## Notes

- Tokens are stored in **server session memory** (not a database) to keep this modular and avoid changing your DB schema.
- For production: put behind HTTPS, set `cookie.secure=true`, and use a persistent session store (Redis/etc.).

