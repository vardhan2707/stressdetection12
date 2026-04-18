"""
Google Fit service for Stress Detection dashboard.
Fetches heart rate from Google Fit (e.g. synced from Noise smartwatch) using the Fitness API.
"""

import os
from typing import List, Optional, Tuple, Union, Dict, Any

# Scopes: heart_rate.read for BPM; body.read for heart_rate.summary (some devices use this)
SCOPES = [
    "https://www.googleapis.com/auth/fitness.heart_rate.read",
    "https://www.googleapis.com/auth/fitness.body.read",
]

# Data types
HEART_RATE_DATA_TYPE = "com.google.heart_rate.bpm"
HEART_RATE_SUMMARY_TYPE = "com.google.heart_rate.summary"

# Known heart rate data source IDs to query (in order; first with data can be used)
HEART_RATE_DATA_SOURCES = [
    "derived:com.google.heart_rate.bpm:com.google.android.gms:merge_heart_rate_bpm",
    "derived:com.google.heart_rate.bpm:com.google.android.gms:from_devices",
    "raw:com.google.heart_rate.bpm",
]


def _find_credentials_path(base_dir: Optional[str] = None) -> Optional[str]:
    """Resolve path to credentials file. Prefer project root (parent of app dir) or app dir."""
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(os.path.dirname(base_dir), "credentials.json"),
        os.path.join(os.path.dirname(base_dir), "credentials.json.json"),
        os.path.join(base_dir, "credentials.json"),
        os.path.join(base_dir, "credentials.json.json"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def get_heart_rate_from_google_fit(
    credentials_path: Optional[str] = None,
    base_dir: Optional[str] = None,
    return_debug: bool = False,
    allow_interactive_auth: bool = True,
) -> Union[Optional[int], Tuple[Optional[int], dict]]:
    """
    Authenticate with Google using credentials.json, then fetch the most recent
    heart rate value from Google Fit (Fitness API).

    Returns:
        If return_debug=False: most recent heart rate in bpm (int) or None.
        If return_debug=True: (hr_or_none, debug_dict) where debug_dict has
        "sources_count" and "message" when no HR was found (to show in UI).
    """
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as e:
        raise ImportError(
            "Google Fit support requires: google-auth, google-auth-oauthlib, google-api-python-client. "
            "Install with: pip install google-auth google-auth-oauthlib google-api-python-client"
        ) from e

    creds_path = credentials_path or _find_credentials_path(base_dir)
    if not creds_path or not os.path.isfile(creds_path):
        return None

    token_path = os.path.join(os.path.dirname(creds_path), "google_fit_token.json")
    creds = None
    if os.path.exists(token_path):
        try:
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        except Exception:
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        if not creds:
            if not allow_interactive_auth:
                if return_debug:
                    return (None, {"sources_count": 0, "message": "Sign in required. Use the 'Fetch Heart Rate from Smartwatch' button to open Google sign-in once."})
                return None
            try:
                flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                creds = flow.run_local_server(port=0)
            except Exception:
                raise  # Let caller show auth failure
        if token_path:
            try:
                with open(token_path, "w") as f:
                    f.write(creds.to_json())
            except Exception:
                pass

    service = build("fitness", "v1", credentials=creds)
    import time
    end_ms = int(time.time() * 1000)
    # Last 24 hours only
    window_ms = 24 * 60 * 60 * 1000
    start_ms = end_ms - window_ms
    end_nanos = end_ms * 1_000_000
    start_nanos = start_ms * 1_000_000
    dataset_id_24h = f"{start_nanos}-{end_nanos}"

    def _bpm_from_point(point):
        vals = point.get("value") or []
        if not vals:
            return None
        v = vals[0]
        if "fpVal" in v:
            bpm = float(v["fpVal"])
            if 20 <= bpm <= 250:
                return int(round(bpm))
        if "intVal" in v:
            bpm = int(v["intVal"])
            if 20 <= bpm <= 250:
                return bpm
        return None

    # Collect candidates with minimal metadata so we can prefer true BPM points.
    # Each candidate: {"ts": endTimeNanos, "bpm": int, "kind": "bpm"|"summary"}
    all_candidates: List[Dict[str, Any]] = []

    def _collect_from_points(points: list) -> None:
        for point in points or []:
            bpm = _bpm_from_point(point)
            if bpm is not None:
                ts = int(point.get("endTimeNanos") or 0)
                if ts > 0:
                    all_candidates.append({"ts": ts, "bpm": bpm, "kind": "bpm"})

    def _bpm_from_summary_point(point) -> Optional[Tuple[int, int]]:
        """Parse heart_rate.summary point: average/min/max in bpm. Returns (endTimeNanos, bpm) or None."""
        vals = point.get("value") or []
        if not vals:
            return None
        ts = int(point.get("endTimeNanos") or 0)
        if ts <= 0:
            return None
        # Summary can be single fpVal (average) or list of values; try average first
        for v in vals:
            if "fpVal" in v:
                bpm = float(v["fpVal"])
                if 20 <= bpm <= 250:
                    return (ts, int(round(bpm)))
            if "intVal" in v:
                bpm = int(v["intVal"])
                if 20 <= bpm <= 250:
                    return (ts, bpm)
        return None

    # 1) Aggregate by data type (all sources in one bucket) — last 24 hours
    body = {
        "aggregateBy": [{"dataTypeName": HEART_RATE_DATA_TYPE}],
        "bucketByTime": {"durationMillis": window_ms},
        "startTimeMillis": start_ms,
        "endTimeMillis": end_ms,
    }
    try:
        result = (
            service.users()
            .dataset()
            .aggregate(userId="me", body=body)
            .execute()
        )
        for bucket in result.get("bucket") or []:
            for dataset in bucket.get("dataset") or []:
                _collect_from_points(dataset.get("point") or [])
    except Exception:
        pass

    # 1b) Heart rate summary (some devices e.g. Noise write here) — 15-min buckets, last 24h
    try:
        body_summary = {
            "aggregateBy": [{"dataTypeName": HEART_RATE_SUMMARY_TYPE}],
            "bucketByTime": {"durationMillis": 15 * 60 * 1000},
            "startTimeMillis": start_ms,
            "endTimeMillis": end_ms,
        }
        result_summary = (
            service.users()
            .dataset()
            .aggregate(userId="me", body=body_summary)
            .execute()
        )
        for bucket in result_summary.get("bucket") or []:
            for dataset in bucket.get("dataset") or []:
                for point in dataset.get("point") or []:
                    pair = _bpm_from_summary_point(point)
                    if pair:
                        ts, bpm = pair
                        all_candidates.append({"ts": ts, "bpm": bpm, "kind": "summary"})
    except Exception:
        pass

    # 2) Try each known data source in order; use first source that has data (then still merge with aggregate/list for best coverage, or use first-only — we merge all and take newest for robustness)
    for data_source_id in HEART_RATE_DATA_SOURCES:
        try:
            ds = (
                service.users()
                .dataSources()
                .datasets()
                .get(
                    userId="me",
                    dataSourceId=data_source_id,
                    datasetId=dataset_id_24h,
                    limit=128,
                )
                .execute()
            )
            _collect_from_points(ds.get("point") or [])
        except Exception:
            continue

    # 3) List all heart rate data sources (includes any device-specific not in HEART_RATE_DATA_SOURCES) — last 24 hours
    try:
        list_result = (
            service.users()
            .dataSources()
            .list(userId="me", dataTypeName=HEART_RATE_DATA_TYPE)
            .execute()
        )
        sources = list_result.get("dataSource") or []
    except Exception:
        sources = []
    num_sources = len(sources)
    for source in sources:
        data_source_id = source.get("dataStreamId") or source.get("dataSourceId")
        if not data_source_id:
            continue
        try:
            ds = (
                service.users()
                .dataSources()
                .datasets()
                .get(
                    userId="me",
                    dataSourceId=data_source_id,
                    datasetId=dataset_id_24h,
                    limit=128,
                )
                .execute()
            )
            _collect_from_points(ds.get("point") or [])
        except Exception:
            continue

    # Choose best candidate:
    # - Prefer newest BPM point (instant reading) if it's not too stale.
    # - Otherwise fall back to newest summary.
    if all_candidates:
        # newest by ts
        newest_any = max(all_candidates, key=lambda x: int(x["ts"]))
        newest_bpm = None
        bpm_candidates = [c for c in all_candidates if c.get("kind") == "bpm"]
        if bpm_candidates:
            newest_bpm = max(bpm_candidates, key=lambda x: int(x["ts"]))

        # Staleness check (nanos -> ms)
        def _age_minutes(cand: Dict[str, Any]) -> float:
            ts_ms = int(int(cand["ts"]) / 1_000_000)
            return (end_ms - ts_ms) / 60000.0

        chosen = newest_any
        if newest_bpm is not None:
            age_min = _age_minutes(newest_bpm)
            # If we have a fairly recent BPM point, use it (Noise summary can be a bucket average).
            if age_min <= 30:
                chosen = newest_bpm

        bpm = int(chosen["bpm"])
        if return_debug:
            debug = {
                "sources_count": num_sources,
                "chosen_kind": chosen.get("kind"),
                "chosen_endTimeNanos": int(chosen.get("ts") or 0),
            }
            return (bpm, debug)
        return bpm

    if return_debug:
        if num_sources == 0:
            msg = "This Google account has no heart rate data sources. Add a device (e.g. Noise + NoiseFit sync) in Google Fit."
        else:
            msg = f"This account has {num_sources} heart rate source(s) but no data in the last 24 hours. Sync your watch in NoiseFit and try again."
        return (None, {"sources_count": num_sources, "message": msg})
    return None


def get_latest_heart_rate(
    credentials_path: Optional[str] = None,
    base_dir: Optional[str] = None,
    allow_interactive_auth: bool = False,
) -> Optional[int]:
    """
    Fetch the most recent heart rate (BPM) from Google Fit (last 24 hours).
    Queries merge_heart_rate_bpm, from_devices, and all raw heart rate sources.
    Uses existing Google OAuth credentials in the project.

    When allow_interactive_auth=False (default for polling/live mode), never
    opens a browser; returns None if credentials are missing or expired.
    Use the dashboard "Fetch Heart Rate from Smartwatch" button to sign in.

    Returns:
        Most recent BPM as int, or None if no data or no credentials.
    """
    result = get_heart_rate_from_google_fit(
        credentials_path=credentials_path,
        base_dir=base_dir,
        return_debug=False,
        allow_interactive_auth=allow_interactive_auth,
    )
    return result if isinstance(result, int) else None
