"""
RepoRx - Prescriptions (Phase 5).
Plain-English recommendations from weak or declining metrics.
Calm, constructive, non-judgmental. Reflect trends, not just snapshots.
"""

from typing import Any, Optional


def generate_prescriptions(metrics: dict, deltas_30: Optional[dict] = None, deltas_90: Optional[dict] = None) -> list[str]:
    """
    Return list of plain-English recommendations.
    Uses weak metrics and declining trends.
    """
    out = []
    deltas_30 = deltas_30 or {}
    deltas_90 = deltas_90 or {}

    # Responsiveness
    med_first = metrics.get("median_time_to_first_response_hours")
    if med_first is not None and med_first > 72:
        out.append("Issue response times are on the slower side — consider triaging weekly or adding response-time expectations.")
    if deltas_30 and deltas_30.get("open_issues", {}).get("delta", 0) > 3:
        out.append("Issue response times may be increasing as backlog grows — consider triaging weekly.")

    # Hygiene
    if not metrics.get("has_security"):
        out.append("No SECURITY.md detected — adding one improves trust and gives contributors a clear path to report issues.")
    if not metrics.get("has_readme"):
        out.append("A README helps newcomers understand the project — consider adding one if missing.")
    if not metrics.get("has_code_of_conduct"):
        out.append("A CODE_OF_CONDUCT.md can make the community more welcoming and set expectations.")
    if not metrics.get("has_contributing"):
        out.append("CONTRIBUTING.md helps contributors know how to participate — consider adding guidelines.")
    if not metrics.get("has_license"):
        out.append("A LICENSE file clarifies how others can use the project.")

    # Backlog
    backlog_trend = metrics.get("backlog_growth_trend")
    if backlog_trend == "up":
        out.append("Backlog growth is trending upward — consider a triage session or closing outdated issues.")
    open_issues = metrics.get("open_issues") or 0
    if open_issues > 30:
        out.append("The open-issue count is high — triaging or closing stale issues can help keep the backlog manageable.")
    if deltas_90.get("open_issues", {}).get("delta", 0) > 10:
        out.append("Open issues have increased over the last 90 days — consider dedicating time to triage or closure.")

    # Activity
    days_since = metrics.get("days_since_last_commit")
    if days_since is not None and days_since > 90:
        out.append("It’s been a while since the last commit — even small updates or dependency bumps can signal that the project is maintained.")
    commits_30 = metrics.get("commits_30d") or 0
    if commits_30 == 0 and metrics.get("open_issues", 0) > 0:
        out.append("No recent commits with open issues — consider a small release or status update to show the project is active.")
    if deltas_30.get("commits_30d", {}).get("delta", 0) < -5:
        out.append("Commit activity has dropped compared to last month — scheduling regular maintenance can help.")

    # Risk / burnout
    pct_top = metrics.get("pct_commits_top_contributor") or 0
    if pct_top > 70:
        out.append("One contributor carries most of the commits — encouraging more contributors can reduce burnout and bus factor.")
    if metrics.get("stale_issues_count", 0) > 5:
        out.append("Several issues have had no activity for over 60 days — consider labeling or closing them to keep the backlog clear.")
    if metrics.get("stale_prs_count", 0) > 3:
        out.append("Some PRs have been open without activity for a while — reviewing or closing them can help keep the queue manageable.")

    # Community
    if metrics.get("unique_contributors_90d", 0) == 1:
        out.append("Only one contributor in the last 90 days — contribution guidelines or good-first-issue labels can attract more participants.")
    if metrics.get("stars", 0) == 0 and metrics.get("has_readme"):
        out.append("Adding a clear README with examples and links can help the project get more visibility and stars.")

    # Sentiment (if available)
    sentiment = metrics.get("sentiment_score")
    if sentiment is not None and sentiment < 50:
        out.append("Community sentiment in issues/comments is on the negative side — mediation guidelines or a code of conduct may help.")

    # Dedupe and limit
    seen = set()
    unique = []
    for p in out:
        if p not in seen and len(unique) < 12:
            seen.add(p)
            unique.append(p)
    return unique
