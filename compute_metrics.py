"""
RepoRx - Compute all extended metrics and pillar scores from raw data.
Uses metrics_ext (one metric = one function), scoring (pillars), and optional history (deltas).
"""

from typing import Any, Optional

from metrics_ext import (
    commits_last_n_days,
    issues_opened_last_n_days,
    issues_closed_last_n_days,
    prs_opened_last_n_days,
    prs_merged_last_n_days,
    time_since_last_commit_days,
    time_since_last_release_days,
    average_release_cadence_days,
    median_time_to_first_response_hours,
    median_time_to_close_issues_hours,
    median_time_to_merge_prs_hours,
    pct_issues_closed_last_90_days,
    pct_prs_merged_last_90_days,
    open_issues_count,
    open_pr_count,
    stale_issues_count,
    stale_prs_count,
    backlog_growth_trend,
    has_readme,
    has_license,
    has_contributing,
    has_code_of_conduct,
    has_security,
    has_changelog,
    license_type,
    github_actions_workflows_present,
    unique_contributors_last_90_days,
    pct_commits_top_contributor,
    active_maintainers_merging_prs,
    stars_count_current,
    forks_count_current,
    stars_gained_since,
    fork_growth_since,
    issue_participation_count_unique_commenters,
    external_vs_core_contributors,
)
from scoring import pillar_scores, overall_score_from_pillars
from utils import analyze_sentiment

# Optional: history for deltas
try:
    from history import get_deltas
except ImportError:
    get_deltas = None


def _first_response_hours_list(data: dict) -> list:
    """List of hours to first response per issue (from created_at to first comment)."""
    issues = data.get("issues") or []
    first_by_issue = data.get("first_response_by_issue") or {}
    out = []
    for i in issues:
        if i.get("is_pull"):
            continue
        created = i.get("created_at")
        first_comment = first_by_issue.get(i.get("number"))
        if not created or not first_comment:
            continue
        c_naive = created.replace(tzinfo=None) if getattr(created, "tzinfo", None) else created
        f_naive = first_comment.replace(tzinfo=None) if getattr(first_comment, "tzinfo", None) else first_comment
        delta = (f_naive - c_naive).total_seconds() / 3600
        if delta >= 0:
            out.append(delta)
    return out


def _time_to_close_issues_hours(data: dict) -> list:
    """List of hours from created to closed for closed issues."""
    issues = data.get("issues") or []
    out = []
    for i in issues:
        if i.get("state") != "closed" or i.get("is_pull"):
            continue
        created = i.get("created_at")
        closed = i.get("closed_at")
        if not created or not closed:
            continue
        c_naive = created.replace(tzinfo=None) if getattr(created, "tzinfo", None) else created
        cl_naive = closed.replace(tzinfo=None) if getattr(closed, "tzinfo", None) else closed
        delta = (cl_naive - c_naive).total_seconds() / 3600
        if delta >= 0:
            out.append(delta)
    return out


def _time_to_merge_prs_hours(pulls: list) -> list:
    """List of hours from created to merged for merged PRs."""
    out = []
    for p in pulls:
        if not p.get("merged") or not p.get("created_at") or not p.get("merged_at"):
            continue
        created = p["created_at"]
        merged = p["merged_at"]
        c_naive = created.replace(tzinfo=None) if getattr(created, "tzinfo", None) else created
        m_naive = merged.replace(tzinfo=None) if getattr(merged, "tzinfo", None) else merged
        delta = (m_naive - c_naive).total_seconds() / 3600
        if delta >= 0:
            out.append(delta)
    return out


def _last_commit_date(data: dict):
    """Earliest commit date in commit_dates (most recent is first in list from API)."""
    dates = data.get("commit_dates") or []
    if not dates:
        return None
    return max(dates, key=lambda d: d.replace(tzinfo=None) if getattr(d, "tzinfo", None) else d)


def compute_all_metrics(
    data: dict,
    repo_full_name: str = "",
    open_issues_90d_ago: Optional[int] = None,
    stars_past: Optional[int] = None,
    forks_past: Optional[int] = None,
) -> dict:
    """
    From extended raw data, compute every metric and pillar scores.
    Returns dict with raw metrics + activity_score, responsiveness_score, hygiene_score,
    community_score, risk_score, overall_score, and keys needed for history (commits_7d, etc.).
    """
    issues = data.get("issues") or []
    pulls = data.get("pulls") or []
    comments = data.get("comments") or []
    contributors = data.get("contributors") or []
    root_files = data.get("root_files") or []
    commit_dates = data.get("commit_dates") or []
    releases = data.get("releases") or []

    # Activity
    commits_7d = commits_last_n_days(commit_dates, 7)
    commits_30d = commits_last_n_days(commit_dates, 30)
    commits_90d = commits_last_n_days(commit_dates, 90)
    issues_opened_30 = issues_opened_last_n_days(issues, 30)
    issues_closed_30 = issues_closed_last_n_days(issues, 30)
    issues_opened_90 = issues_opened_last_n_days(issues, 90)
    issues_closed_90 = issues_closed_last_n_days(issues, 90)
    prs_opened_30 = prs_opened_last_n_days(pulls, 30)
    prs_merged_30 = prs_merged_last_n_days(pulls, 30)
    prs_opened_90 = prs_opened_last_n_days(pulls, 90)
    prs_merged_90 = prs_merged_last_n_days(pulls, 90)
    last_commit = _last_commit_date(data)
    days_since_commit = time_since_last_commit_days(last_commit)
    last_release = releases[0]["published_at"] if releases else None
    days_since_release = time_since_last_release_days(last_release)
    release_dates = [r["published_at"] for r in releases]
    avg_release_cadence = average_release_cadence_days(release_dates)

    # Responsiveness
    first_response_hours = _first_response_hours_list(data)
    time_to_close_hours = _time_to_close_issues_hours(data)
    time_to_merge_hours = _time_to_merge_prs_hours(pulls)
    med_first = median_time_to_first_response_hours(first_response_hours)
    med_close = median_time_to_close_issues_hours(time_to_close_hours)
    med_merge = median_time_to_merge_prs_hours(time_to_merge_hours)
    pct_issues_closed_90 = pct_issues_closed_last_90_days(issues_opened_90, issues_closed_90)
    pct_prs_merged_90 = pct_prs_merged_last_90_days(prs_merged_90, prs_opened_90)

    # Backlog & risk
    open_issues = open_issues_count(issues)
    open_prs = open_pr_count(pulls)
    stale_issues = stale_issues_count(issues, 60)
    stale_prs = stale_prs_count(pulls, 60)
    backlog_trend = backlog_growth_trend(open_issues, open_issues_90d_ago)

    # Hygiene
    has_readme_ = has_readme(root_files)
    has_license_ = has_license(root_files)
    has_contributing_ = has_contributing(root_files)
    has_code_of_conduct_ = has_code_of_conduct(root_files)
    has_security_ = has_security(root_files)
    has_changelog_ = has_changelog(root_files)
    license_obj = data.get("license_obj")
    lic_type = license_type(license_obj) if license_obj else "Unknown"
    workflows_count = data.get("workflows_count", 0)
    gh_actions = github_actions_workflows_present(workflows_count)

    # Contributors
    # Unique contributors in 90d: from commit_dates we don't have author per commit; use contributors list as proxy
    contributor_logins_90 = [c["login"] for c in contributors]  # API doesn't filter by date; we use all
    unique_contributors_90d = unique_contributors_last_90_days(contributor_logins_90)
    pct_top = pct_commits_top_contributor(contributors)
    merge_logins = [p.get("merged_by") for p in pulls if p.get("merged_by")]
    active_maintainers = active_maintainers_merging_prs(merge_logins)
    core_logins = set(merge_logins)  # maintainers as core
    external, core_cnt = external_vs_core_contributors(contributors, core_logins)

    # Community
    stargazers = data.get("stargazers_count", 0) or stars_count_current(0)
    forks = data.get("forks_count", 0) or forks_count_current(0)
    stars_gained_30 = stars_gained_since(stargazers, stars_past) if stars_past is not None else None
    fork_growth = fork_growth_since(forks, forks_past) if forks_past is not None else None
    issue_participation = issue_participation_count_unique_commenters(comments)

    # Sentiment (existing analysis)
    sent_result = analyze_sentiment(issues, comments)
    sentiment_score = sent_result.get("score")

    # Vuln count for risk
    vuln_count = len(data.get("vuln_alerts") or [])

    metrics = {
        "commits_7d": commits_7d,
        "commits_30d": commits_30d,
        "commits_90d": commits_90d,
        "issues_opened_30": issues_opened_30,
        "issues_closed_30": issues_closed_30,
        "issues_opened_90": issues_opened_90,
        "issues_closed_90": issues_closed_90,
        "prs_opened_30": prs_opened_30,
        "prs_merged_30": prs_merged_30,
        "prs_opened_90": prs_opened_90,
        "prs_merged_90": prs_merged_90,
        "days_since_last_commit": days_since_commit,
        "days_since_last_release": days_since_release,
        "avg_release_cadence_days": avg_release_cadence,
        "median_time_to_first_response_hours": med_first,
        "median_time_to_close_issues_hours": med_close,
        "median_time_to_merge_prs_hours": med_merge,
        "pct_issues_closed_90d": pct_issues_closed_90,
        "pct_prs_merged_90d": pct_prs_merged_90,
        "open_issues": open_issues,
        "open_prs": open_prs,
        "stale_issues_count": stale_issues,
        "stale_prs_count": stale_prs,
        "backlog_growth_trend": backlog_trend,
        "has_readme": has_readme_,
        "has_license": has_license_,
        "has_contributing": has_contributing_,
        "has_code_of_conduct": has_code_of_conduct_,
        "has_security": has_security_,
        "has_changelog": has_changelog_,
        "license_type": lic_type,
        "github_actions_present": gh_actions,
        "unique_contributors_90d": unique_contributors_90d,
        "pct_commits_top_contributor": pct_top,
        "active_maintainers": active_maintainers,
        "external_contributors": external,
        "core_contributors": core_cnt,
        "stars": stargazers,
        "forks": forks,
        "stars_gained_30": stars_gained_30,
        "fork_growth": fork_growth,
        "issue_participation_count": issue_participation,
        "sentiment_score": sentiment_score,
        "vuln_count": vuln_count,
        "contributors_count": len(contributors),
    }

    # For history and graphs
    metrics["open_issues"] = open_issues
    metrics["open_prs"] = open_prs

    # Deltas (if history available)
    deltas_30 = get_deltas(repo_full_name, metrics, 30) if get_deltas and repo_full_name else None
    deltas_90 = get_deltas(repo_full_name, metrics, 90) if get_deltas and repo_full_name else None

    # Pillar scores
    pillars = pillar_scores(metrics, deltas_30, deltas_90)
    metrics.update(pillars)
    metrics["overall_score"] = overall_score_from_pillars(pillars)

    return metrics
