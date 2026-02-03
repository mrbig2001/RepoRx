"""
RepoRx - Pillar-based scoring (Phase 4).
Activity, Responsiveness, Hygiene, Community, Risk.
Scores degrade with bad trends. 100 is rare.
"""

from typing import Any, Optional

# Weights for overall (must sum to 1.0). Kept meaningful as metrics expand.
PILLAR_WEIGHTS = {
    "activity": 0.25,
    "responsiveness": 0.25,
    "hygiene": 0.20,
    "community": 0.15,
    "risk": 0.15,
}


def _cap(score: float) -> float:
    return max(0.0, min(100.0, round(score, 1)))


def score_activity(metrics: dict, deltas: Optional[dict] = None) -> float:
    """
    Activity: commits (7/30/90d), issues/PRs opened and closed, time since last commit/release,
    release cadence. Degrades if commits drop or backlog trend up.
    """
    commits_7 = metrics.get("commits_7d") or 0
    commits_30 = metrics.get("commits_30d") or 0
    commits_90 = metrics.get("commits_90d") or 0
    days_since_commit = metrics.get("days_since_last_commit")
    days_since_release = metrics.get("days_since_last_release")
    avg_release_cadence = metrics.get("avg_release_cadence_days")

    # Base from recent activity
    base = 0.0
    if commits_90 > 0:
        base = 40.0
    if commits_30 > 0:
        base = 60.0
    if commits_7 > 0:
        base = 80.0
    if commits_7 >= 5:
        base = 95.0

    # Penalize long inactivity
    if days_since_commit is not None:
        if days_since_commit > 90:
            base -= 30
        elif days_since_commit > 30:
            base -= 15
        elif days_since_commit > 7:
            base -= 5

    # Release cadence: having releases is good; very long gap is bad
    if days_since_release is not None and days_since_release > 365:
        base -= 10
    if avg_release_cadence is not None and avg_release_cadence > 180:
        base -= 5

    # Trend: if commit delta is negative, slight penalty
    if deltas and "commits_30d" in deltas and deltas["commits_30d"].get("delta", 0) < -5:
        base -= 5

    return _cap(base)


def score_responsiveness(metrics: dict, deltas: Optional[dict] = None) -> float:
    """
    Responsiveness: median time to first response, time to close/merge, % closed/merged.
    """
    med_first = metrics.get("median_time_to_first_response_hours")
    med_close = metrics.get("median_time_to_close_issues_hours")
    med_merge = metrics.get("median_time_to_merge_prs_hours")
    pct_issues_closed = metrics.get("pct_issues_closed_90d")
    pct_prs_merged = metrics.get("pct_prs_merged_90d")

    base = 70.0  # Start neutral

    if med_first is not None:
        if med_first <= 24:
            base += 15
        elif med_first <= 72:
            base += 5
        elif med_first > 168:  # 1 week
            base -= 15
        elif med_first > 72:
            base -= 5

    if pct_issues_closed is not None:
        if pct_issues_closed >= 50:
            base += 10
        elif pct_issues_closed < 20:
            base -= 10
    if pct_prs_merged is not None:
        if pct_prs_merged >= 70:
            base += 5
        elif pct_prs_merged < 30:
            base -= 5

    if med_close is not None and med_close > 168:
        base -= 5
    if med_merge is not None and med_merge > 168:
        base -= 5

    return _cap(base)


def score_hygiene(metrics: dict, _deltas: Optional[dict] = None) -> float:
    """
    Hygiene: README, LICENSE, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, CHANGELOG,
    license type, GitHub Actions.
    """
    base = 50.0
    if metrics.get("has_readme"):
        base += 15
    if metrics.get("has_license"):
        base += 15
    if metrics.get("has_contributing"):
        base += 5
    if metrics.get("has_code_of_conduct"):
        base += 5
    if metrics.get("has_security"):
        base += 5
    if metrics.get("has_changelog"):
        base += 3
    if metrics.get("github_actions_present"):
        base += 2
    if metrics.get("license_type") and metrics.get("license_type") != "Unknown":
        base += 2  # Known license
    return _cap(base)


def score_community(metrics: dict, deltas: Optional[dict] = None) -> float:
    """
    Community: stars, forks, unique contributors, issue participation, sentiment.
    """
    base = 50.0
    stars = metrics.get("stars") or 0
    forks = metrics.get("forks") or 0
    unique_contributors_90 = metrics.get("unique_contributors_90d") or 0
    issue_participation = metrics.get("issue_participation_count") or 0
    sentiment_score = metrics.get("sentiment_score")  # 0-100 from existing analysis

    if unique_contributors_90 >= 5:
        base += 15
    elif unique_contributors_90 >= 2:
        base += 10
    elif unique_contributors_90 >= 1:
        base += 5
    if issue_participation >= 3:
        base += 10
    elif issue_participation >= 1:
        base += 5
    if stars >= 100:
        base += 10
    elif stars >= 10:
        base += 5
    if forks >= 5:
        base += 5
    if sentiment_score is not None:
        base += (sentiment_score - 50) / 5  # Slight boost/penalty from sentiment
    if deltas and "stars" in deltas and deltas["stars"].get("delta", 0) > 0:
        base += 3  # Growing stars
    return _cap(base)


def score_risk(metrics: dict, deltas: Optional[dict] = None) -> float:
    """
    Risk: vuln count, open issues/PRs, stale issues/PRs, backlog trend, burnout.
    """
    base = 100.0
    vuln = metrics.get("vuln_count") or 0
    open_issues = metrics.get("open_issues") or 0
    open_prs = metrics.get("open_prs") or 0
    stale_issues = metrics.get("stale_issues_count") or 0
    stale_prs = metrics.get("stale_prs_count") or 0
    backlog_trend = metrics.get("backlog_growth_trend")
    pct_top_contributor = metrics.get("pct_commits_top_contributor") or 0

    base -= vuln * 10
    if open_issues > 50:
        base -= 15
    elif open_issues > 20:
        base -= 5
    if open_prs > 20:
        base -= 10
    elif open_prs > 10:
        base -= 5
    base -= min(15, stale_issues * 2)
    base -= min(10, stale_prs * 2)
    if backlog_trend == "up":
        base -= 10
    if pct_top_contributor > 70:
        base -= 10
    elif pct_top_contributor > 50:
        base -= 5

    if deltas and "open_issues" in deltas and deltas["open_issues"].get("delta", 0) > 5:
        base -= 5
    return _cap(base)


def pillar_scores(metrics: dict, deltas_30: Optional[dict] = None, deltas_90: Optional[dict] = None) -> dict:
    """Return all five pillar scores. Deltas optional for trend degradation."""
    deltas = deltas_30 or {}
    return {
        "activity_score": score_activity(metrics, deltas),
        "responsiveness_score": score_responsiveness(metrics, deltas),
        "hygiene_score": score_hygiene(metrics, deltas),
        "community_score": score_community(metrics, deltas),
        "risk_score": score_risk(metrics, deltas),
    }


def overall_score_from_pillars(pillar_scores_dict: dict) -> float:
    """Weighted overall from pillars. 100 is rare."""
    total = 0.0
    for name, weight in PILLAR_WEIGHTS.items():
        key = f"{name}_score"
        total += (pillar_scores_dict.get(key) or 0) * weight
    return _cap(total)
