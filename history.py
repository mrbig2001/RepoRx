"""
RepoRx - Historical storage and trend deltas (Phase 2).
Local SQLite only. No cloud.
"""

import json
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Optional

# Default DB path next to app
_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repox_history.db")

# Keys we persist for trends and graphs
TRACKED_KEYS = [
    "overall_score",
    "activity_score",
    "responsiveness_score",
    "hygiene_score",
    "community_score",
    "risk_score",
    "commits_7d",
    "commits_30d",
    "commits_90d",
    "open_issues",
    "open_prs",
    "stars",
    "forks",
    "contributors_count",
]


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(_DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def _init_db() -> None:
    with _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo TEXT NOT NULL,
                scan_ts TEXT NOT NULL,
                metrics_json TEXT NOT NULL,
                UNIQUE(repo, scan_ts)
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_scans_repo_ts ON scans(repo, scan_ts)")


def save_scan(repo_full_name: str, metrics: dict) -> None:
    """Persist one scan. metrics can include any keys; we store tracked ones + overall/pillar scores."""
    _init_db()
    scan_ts = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    blob = {k: v for k, v in metrics.items() if k in TRACKED_KEYS or k.endswith("_score")}
    # Ensure we have at least the keys we need for graphs
    for k in TRACKED_KEYS:
        if k not in blob and k in metrics:
            blob[k] = metrics[k]
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO scans (repo, scan_ts, metrics_json) VALUES (?, ?, ?)",
            (repo_full_name, scan_ts, json.dumps(blob)),
        )


def get_history(repo_full_name: str, limit: int = 100) -> list[dict]:
    """Return list of past scans for repo, newest first. Each item has scan_ts and metric keys."""
    _init_db()
    with _conn() as c:
        rows = c.execute(
            "SELECT scan_ts, metrics_json FROM scans WHERE repo = ? ORDER BY scan_ts DESC LIMIT ?",
            (repo_full_name, limit),
        ).fetchall()
    out = []
    for r in rows:
        rec = {"scan_ts": r["scan_ts"], **json.loads(r["metrics_json"])}
        out.append(rec)
    return out


def get_previous_scan(repo_full_name: str) -> Optional[dict]:
    """Latest scan before now (same day allowed)."""
    hist = get_history(repo_full_name, limit=2)
    return hist[1] if len(hist) >= 2 else (hist[0] if len(hist) == 1 else None)


def get_deltas(repo_full_name: str, current: dict, days: int = 30) -> dict:
    """
    Compare current metrics to scan from ~days ago.
    Returns dict of key -> {current, past, delta} for numeric keys.
    """
    hist = get_history(repo_full_name, limit=50)
    if not hist:
        return {}
    cutoff = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    past = None
    for h in hist:
        if h.get("scan_ts", "") <= cutoff:
            past = h
            break
    if not past:
        past = hist[-1] if hist else None
    if not past:
        return {}
    deltas = {}
    for k in TRACKED_KEYS:
        if k not in current or k not in past:
            continue
        try:
            cv, pv = current.get(k), past.get(k)
            if cv is None or pv is None:
                continue
            cv, pv = float(cv), float(pv)
            deltas[k] = {"current": cv, "past": pv, "delta": round(cv - pv, 2)}
        except (TypeError, ValueError):
            continue
    return deltas


def get_past_scan_for_deltas(repo_full_name: str, days: int = 90) -> Optional[dict]:
    """Return the scan closest to (but before) days ago, for passing into compute_all_metrics."""
    hist = get_history(repo_full_name, limit=50)
    if not hist:
        return None
    cutoff = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for h in hist:
        if h.get("scan_ts", "") <= cutoff:
            return h
    return hist[-1] if hist else None


def get_series_for_graph(repo_full_name: str, key: str, limit: int = 50) -> tuple[list, list]:
    """Return (dates, values) for a metric key, for line graphs. Dates as strings."""
    hist = get_history(repo_full_name, limit=limit)
    dates = []
    values = []
    for h in reversed(hist):
        if key in h and h[key] is not None:
            try:
                values.append(float(h[key]))
                dates.append(h["scan_ts"][:10])
            except (TypeError, ValueError):
                pass
    return (dates, values)
