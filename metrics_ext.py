"""
RepoRx - Extended metrics (Phase 1).
One metric = one function. Grouped by domain.
GitHub REST API only, read-only.
"""

from datetime import datetime, timedelta
from typing import Any, Optional
import statistics

# ---------------------------------------------------------------------------
# ACTIVITY & MOMENTUM
# ---------------------------------------------------------------------------


def commits_last_n_days(commit_dates: list, n: int) -> int:
    """Commits in last n days. commit_dates: list of commit datetime objects."""
    if not commit_dates:
        return 0
    cutoff = (datetime.utcnow() - timedelta(days=n)).replace(tzinfo=None)
    total = 0
    for d in commit_dates:
        if d is None:
            continue
        d_naive = d.replace(tzinfo=None) if getattr(d, "tzinfo", None) else d
        if d_naive >= cutoff:
            total += 1
    return total


def issues_opened_last_n_days(issues: list, n: int) -> int:
    """Issues opened in last n days."""
    cutoff = datetime.utcnow() - timedelta(days=n)
    count = 0
    for i in issues:
        c = i.get("created_at")
        if not c:
            continue
        d = c.replace(tzinfo=None) if getattr(c, "tzinfo", None) else c
        if d >= cutoff and not i.get("is_pull"):
            count += 1
    return count


def issues_closed_last_n_days(issues: list, n: int) -> int:
    """Issues closed in last n days."""
    cutoff = datetime.utcnow() - timedelta(days=n)
    count = 0
    for i in issues:
        if i.get("state") != "closed" or i.get("is_pull"):
            continue
        c = i.get("closed_at")
        if not c:
            continue
        d = c.replace(tzinfo=None) if getattr(c, "tzinfo", None) else c
        if d >= cutoff:
            count += 1
    return count


def prs_opened_last_n_days(pulls: list, n: int) -> int:
    """PRs opened in last n days."""
    cutoff = datetime.utcnow() - timedelta(days=n)
    return sum(1 for p in pulls if _dt_ge(p.get("created_at"), cutoff))


def prs_merged_last_n_days(pulls: list, n: int) -> int:
    """PRs merged in last n days."""
    cutoff = datetime.utcnow() - timedelta(days=n)
    return sum(1 for p in pulls if p.get("merged") and _dt_ge(p.get("merged_at"), cutoff))


def time_since_last_commit_days(last_commit_date: Optional[datetime]) -> Optional[float]:
    """Days since last commit. Returns None if no commits."""
    if not last_commit_date:
        return None
    d = last_commit_date.replace(tzinfo=None) if getattr(last_commit_date, "tzinfo", None) else last_commit_date
    delta = datetime.utcnow() - d
    return round(delta.total_seconds() / 86400, 1)


def time_since_last_release_days(last_release_date: Optional[datetime]) -> Optional[float]:
    """Days since last release."""
    if not last_release_date:
        return None
    d = last_release_date.replace(tzinfo=None) if getattr(last_release_date, "tzinfo", None) else last_release_date
    delta = datetime.utcnow() - d
    return round(delta.total_seconds() / 86400, 1)


def average_release_cadence_days(release_dates: list) -> Optional[float]:
    """Average days between releases. Requires at least 2 release dates."""
    if not release_dates or len(release_dates) < 2:
        return None
    sorted_dates = sorted(
        (_to_naive(d) for d in release_dates if d is not None),
        reverse=True,
    )[:30]
    if len(sorted_dates) < 2:
        return None
    gaps = [(sorted_dates[i] - sorted_dates[i + 1]).total_seconds() / 86400 for i in range(len(sorted_dates) - 1)]
    return round(statistics.mean(gaps), 1)


# ---------------------------------------------------------------------------
# RESPONSIVENESS
# ---------------------------------------------------------------------------


def median_time_to_first_response_hours(issues_first_response: list) -> Optional[float]:
    """Median time to first response on issues (hours). issues_first_response: list of hours."""
    if not issues_first_response:
        return None
    return round(statistics.median(issues_first_response), 1)


def median_time_to_close_issues_hours(issues_time_to_close: list) -> Optional[float]:
    """Median time to close issues (hours). issues_time_to_close: list of hours."""
    if not issues_time_to_close:
        return None
    return round(statistics.median(issues_time_to_close), 1)


def median_time_to_merge_prs_hours(prs_time_to_merge: list) -> Optional[float]:
    """Median time to merge PRs (hours)."""
    if not prs_time_to_merge:
        return None
    return round(statistics.median(prs_time_to_merge), 1)


def pct_issues_closed_last_90_days(opened_90: int, closed_90: int) -> float:
    """% of issues closed in last 90 days (of those that had activity)."""
    total = opened_90 + closed_90
    if total == 0:
        return 100.0
    return round(100.0 * closed_90 / total, 1)


def pct_prs_merged_last_90_days(merged_90: int, opened_90: int) -> float:
    """% of PRs merged in last 90 days (of opened in window)."""
    if opened_90 == 0:
        return 100.0
    return round(100.0 * merged_90 / opened_90, 1)


# ---------------------------------------------------------------------------
# BACKLOG & RISK
# ---------------------------------------------------------------------------


def open_issues_count(issues: list) -> int:
    """Open issues count (excluding PRs)."""
    return sum(1 for i in issues if i.get("state") == "open" and not i.get("is_pull"))


def open_pr_count(pulls: list) -> int:
    """Open PR count."""
    return sum(1 for p in pulls if p.get("state") == "open")


def stale_issues_count(issues: list, inactive_days: int = 60) -> int:
    """Issues with no activity in the last inactive_days days."""
    cutoff = datetime.utcnow() - timedelta(days=inactive_days)
    count = 0
    for i in issues:
        if i.get("state") != "open" or i.get("is_pull"):
            continue
        # Use updated_at or last comment; fallback to created_at
        u = i.get("updated_at") or i.get("created_at")
        if not u:
            continue
        d = u.replace(tzinfo=None) if getattr(u, "tzinfo", None) else u
        if d < cutoff:
            count += 1
    return count


def stale_prs_count(pulls: list, inactive_days: int = 60) -> int:
    """PRs with no activity in the last inactive_days days."""
    cutoff = datetime.utcnow() - timedelta(days=inactive_days)
    return sum(1 for p in pulls if p.get("state") == "open" and _dt_lt(p.get("updated_at"), cutoff))


def backlog_growth_trend(open_issues_now: int, open_issues_90d_ago: Optional[int]) -> Optional[str]:
    """Trend: 'up', 'down', 'stable'. Requires historical open_issues_90d_ago."""
    if open_issues_90d_ago is None:
        return None
    if open_issues_now > open_issues_90d_ago + 2:
        return "up"
    if open_issues_now < open_issues_90d_ago - 2:
        return "down"
    return "stable"


# ---------------------------------------------------------------------------
# PROJECT HYGIENE
# ---------------------------------------------------------------------------


def has_readme(root_files: list) -> bool:
    """Detect README.md (or README)."""
    names = [f.get("name", "").upper() for f in root_files]
    return "README.MD" in names or "README" in names


def has_license(root_files: list) -> bool:
    """Detect LICENSE file."""
    names = [f.get("name", "").upper() for f in root_files]
    return any(n.startswith("LICENSE") for n in names)


def has_contributing(root_files: list) -> bool:
    """Detect CONTRIBUTING.md."""
    return "CONTRIBUTING.MD" in [f.get("name", "").upper() for f in root_files]


def has_code_of_conduct(root_files: list) -> bool:
    """Detect CODE_OF_CONDUCT.md."""
    return "CODE_OF_CONDUCT.MD" in [f.get("name", "").upper() for f in root_files]


def has_security(root_files: list) -> bool:
    """Detect SECURITY.md."""
    return "SECURITY.MD" in [f.get("name", "").upper() for f in root_files]


def has_changelog(root_files: list) -> bool:
    """Detect CHANGELOG.md."""
    return "CHANGELOG.MD" in [f.get("name", "").upper() for f in root_files]


def license_type(license_obj: Any) -> str:
    """License type from repo.license or similar. Returns key or 'Unknown'."""
    if not license_obj:
        return "Unknown"
    if hasattr(license_obj, "spdx_id") and license_obj.spdx_id:
        return license_obj.spdx_id
    if hasattr(license_obj, "key"):
        return license_obj.key
    if isinstance(license_obj, dict):
        return license_obj.get("spdx_id") or license_obj.get("key") or "Unknown"
    return "Unknown"


def github_actions_workflows_present(workflows_count: int) -> bool:
    """Whether repo has GitHub Actions workflows."""
    return workflows_count > 0


# ---------------------------------------------------------------------------
# CONTRIBUTOR DYNAMICS
# ---------------------------------------------------------------------------


def unique_contributors_last_90_days(contributor_logins: list) -> int:
    """Unique contributors in last 90 days (from commit list)."""
    return len(set(contributor_logins)) if contributor_logins else 0


def pct_commits_top_contributor(contributors: list) -> float:
    """% of commits by top contributor."""
    if not contributors:
        return 0.0
    total = sum(c.get("contributions", 0) for c in contributors)
    if total == 0:
        return 0.0
    top = max(c.get("contributions", 0) for c in contributors)
    return round(100.0 * top / total, 1)


def active_maintainers_merging_prs(merge_logins: list) -> int:
    """Count of users who have merged PRs (active maintainers)."""
    return len(set(merge_logins)) if merge_logins else 0


def external_vs_core_contributors(contributors: list, core_logins: set) -> tuple:
    """Return (external_count, core_count). Core = users in core_logins (e.g. maintainers)."""
    external = sum(1 for c in contributors if c.get("login") not in core_logins)
    core = len(contributors) - external
    return (external, core)


# ---------------------------------------------------------------------------
# COMMUNITY SIGNALS
# ---------------------------------------------------------------------------


def stars_count_current(stargazers_count: int) -> int:
    """Current star count (from repo)."""
    return stargazers_count or 0


def forks_count_current(forks_count: int) -> int:
    """Current fork count."""
    return forks_count or 0


def stars_gained_since(stars_now: int, stars_past: Optional[int]) -> Optional[int]:
    """Stars gained since a past snapshot. Requires history."""
    if stars_past is None:
        return None
    return stars_now - stars_past


def fork_growth_since(forks_now: int, forks_past: Optional[int]) -> Optional[float]:
    """Fork growth rate since past. Requires history."""
    if forks_past is None or forks_past == 0:
        return None
    return round(100.0 * (forks_now - forks_past) / forks_past, 1)


def issue_participation_count_unique_commenters(comments: list) -> int:
    """Unique commenters on issues."""
    logins = set(c.get("user") for c in comments if c.get("user"))
    return len(logins)


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------


def _dt_ge(dt, cutoff: datetime) -> bool:
    if not dt:
        return False
    d = dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt
    return d >= cutoff


def _dt_lt(dt, cutoff: datetime) -> bool:
    if not dt:
        return True
    d = dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt
    return d < cutoff


def _to_naive(dt) -> datetime:
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt
