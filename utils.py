"""
RepoRx - AI-Powered Repo Health Check Dashboard
Utility module: GitHub API fetches, analysis, and helper functions.
"""

import os
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
from dotenv import load_dotenv
from github import Github, GithubException

# Load .env for GITHUB_TOKEN
load_dotenv()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
ISSUES_FETCH_LIMIT = 50
COMMENTS_PER_ISSUE_LIMIT = 20
STALE_BRANCH_DAYS = 90
SENTIMENT_MODEL = "distilbert-base-uncased-finetuned-sst-2-english"
MAX_SENTIMENT_TOKENS = 512

# ---------------------------------------------------------------------------
# GitHub Client & Data Fetching
# ---------------------------------------------------------------------------


def get_github_client() -> Optional[Github]:
    """Create PyGithub client from GITHUB_TOKEN in .env. Returns None if no token."""
    token = os.getenv("GITHUB_TOKEN")
    if not token or token.strip() == "":
        return None
    return Github(token)


def fetch_repo_data(repo_full_name: str) -> dict:
    """
    Fetch all repo health data from GitHub API.
    Handles pagination, rate limits (429), and auth errors (401).
    Returns dict with keys: repo, issues, comments, contributors, vuln_alerts, branches, error.
    """
    result = {
        "repo": None,
        "issues": [],
        "comments": [],
        "contributors": [],
        "vuln_alerts": [],
        "branches": [],
        "error": None,
    }
    client = get_github_client()
    if not client:
        result["error"] = "No GITHUB_TOKEN found in .env"
        return result

    try:
        repo = client.get_repo(repo_full_name)
        result["repo"] = repo
    except GithubException as e:
        if e.status == 404:
            result["error"] = f"Repository '{repo_full_name}' not found."
        elif e.status == 401:
            result["error"] = "Invalid or expired GitHub token. Check GITHUB_TOKEN in .env."
        elif e.status == 429 or (e.status == 403 and "rate limit" in str(e).lower()):
            result["error"] = "GitHub API rate limit exceeded (429). Try again later."
        else:
            result["error"] = str(e.data.get("message", str(e)))
        return result
    except Exception as e:
        result["error"] = str(e)
        return result

    # --- Issues (open + closed, last 50 each) ---
    try:
        open_issues = list(repo.get_issues(state="open"))[:ISSUES_FETCH_LIMIT]
        closed_issues = list(repo.get_issues(state="closed"))[:ISSUES_FETCH_LIMIT]
        seen = set()
        for issue in open_issues + closed_issues:
            if issue.number not in seen:
                seen.add(issue.number)
                result["issues"].append({
                    "number": issue.number,
                    "state": issue.state,
                    "title": issue.title,
                    "body": (issue.body or "")[:2000],
                    "created_at": issue.created_at,
                    "closed_at": getattr(issue, "closed_at", None),
                    "updated_at": getattr(issue, "updated_at", None),
                    "user": issue.user.login if issue.user else "unknown",
                    "is_pull": issue.pull_request is not None,
                })
    except GithubException as e:
        if e.status == 403:
            result["error"] = result["error"] or "Rate limit or permission error fetching issues."
        else:
            result["error"] = result["error"] or str(e)

    # --- Comments on those issues (paginate) ---
    try:
        for issue in result["issues"][:30]:  # limit to first 30 issues for comments
            try:
                gh_issue = repo.get_issue(issue["number"])
                for c in list(gh_issue.get_comments())[:COMMENTS_PER_ISSUE_LIMIT]:
                    result["comments"].append({
                        "issue_number": issue["number"],
                        "body": (c.body or "")[:2000],
                        "user": c.user.login if c.user else "unknown",
                        "created_at": c.created_at,
                    })
            except GithubException:
                continue
    except Exception:
        pass

    # --- Contributors with commit counts ---
    try:
        for c in repo.get_contributors():
            result["contributors"].append({
                "login": c.login,
                "contributions": c.contributions,
            })
    except GithubException as e:
        if e.status != 403:
            result["error"] = result["error"] or str(e)

    # --- Dependency / vulnerability alerts (Dependabot; requires dependency graph) ---
    try:
        if hasattr(repo, "get_vulnerability_alerts"):
            result["vuln_alerts"] = list(repo.get_vulnerability_alerts())
        else:
            result["vuln_alerts"] = []
    except (GithubException, AttributeError, TypeError):
        result["vuln_alerts"] = []

    # --- Branches (for stale check) ---
    try:
        for b in repo.get_branches():
            try:
                commit = b.commit.commit
                last_date = commit.author.date if commit.author else commit.committer.date
                result["branches"].append({
                    "name": b.name,
                    "last_commit_date": last_date,
                })
            except Exception:
                result["branches"].append({"name": b.name, "last_commit_date": None})
    except GithubException as e:
        if e.status != 403:
            result["error"] = result["error"] or str(e)

    return result


# ---------------------------------------------------------------------------
# Extended fetch (Phase 1 metrics) — additive, does not replace fetch_repo_data
# ---------------------------------------------------------------------------

def fetch_repo_data_extended(repo_full_name: str) -> dict:
    """
    Fetch repo data with extended raw data for Phase 1 metrics.
    Returns same structure as fetch_repo_data plus: commit_dates, pulls, releases,
    root_files, workflows_count, stargazers_count, forks_count, license_obj.
    """
    result = fetch_repo_data(repo_full_name)
    if result.get("error") or not result.get("repo"):
        return result
    repo = result["repo"]
    now = datetime.utcnow()

    # Commits in last 90 days (for activity)
    try:
        since_90 = now - timedelta(days=90)
        result["commit_dates"] = []
        for c in repo.get_commits(since=since_90):
            try:
                result["commit_dates"].append(c.commit.author.date if c.commit and c.commit.author else c.commit.committer.date)
            except Exception:
                pass
            if len(result["commit_dates"]) >= 500:
                break
    except (GithubException, Exception):
        result["commit_dates"] = []

    # Pull requests (all states)
    try:
        result["pulls"] = []
        for p in repo.get_pulls(state="all"):
            result["pulls"].append({
                "state": p.state,
                "created_at": p.created_at,
                "updated_at": getattr(p, "updated_at", None),
                "merged_at": getattr(p, "merged_at", None),
                "merged": getattr(p, "merged", False),
                "merged_by": p.merged_by.login if getattr(p, "merged_by", None) else None,
            })
            if len(result["pulls"]) >= 200:
                break
    except (GithubException, Exception):
        result["pulls"] = []

    # Releases
    try:
        result["releases"] = []
        for r in repo.get_releases():
            if getattr(r, "published_at", None):
                result["releases"].append({"published_at": r.published_at})
            if len(result["releases"]) >= 50:
                break
    except (GithubException, Exception):
        result["releases"] = []

    # Root files (README, LICENSE, etc.)
    try:
        contents = repo.get_contents("")
        result["root_files"] = [{"name": c.name} for c in (contents if isinstance(contents, list) else [contents])]
    except (GithubException, Exception):
        result["root_files"] = []

    # GitHub Actions workflows
    try:
        if hasattr(repo, "get_workflows"):
            result["workflows_count"] = len(list(repo.get_workflows()))
        else:
            result["workflows_count"] = 0
    except (GithubException, Exception):
        result["workflows_count"] = 0

    # Repo counts and license
    try:
        result["stargazers_count"] = getattr(repo, "stargazers_count", 0) or 0
        result["forks_count"] = getattr(repo, "forks_count", 0) or 0
        result["license_obj"] = getattr(repo, "license", None)
        if result["license_obj"] and hasattr(result["license_obj"], "license"):
            result["license_obj"] = result["license_obj"].license
    except Exception:
        result["stargazers_count"] = result.get("stargazers_count", 0)
        result["forks_count"] = result.get("forks_count", 0)
        result["license_obj"] = None

    # First response per issue (from comments): earliest comment created_at per issue
    result["first_response_by_issue"] = {}
    for c in result.get("comments") or []:
        num = c.get("issue_number")
        ct = c.get("created_at")
        if num is None or not ct:
            continue
        if num not in result["first_response_by_issue"] or ct < result["first_response_by_issue"][num]:
            result["first_response_by_issue"][num] = ct

    return result


# ---------------------------------------------------------------------------
# Analysis: Security
# ---------------------------------------------------------------------------


def analyze_security(vuln_alerts: list) -> dict:
    """
    Security score: 100 - (vulns * 10), min 0.
    Flag red if > 5 vulns.
    """
    count = len(vuln_alerts) if vuln_alerts else 0
    score = max(0, 100 - count * 10)
    return {
        "score": score,
        "vuln_count": count,
        "flag": "red" if count > 5 else ("yellow" if count > 0 else "green"),
    }


# ---------------------------------------------------------------------------
# Analysis: Code Quality
# ---------------------------------------------------------------------------


def analyze_code_quality(issues: list, branches: list) -> dict:
    """
    Code quality: open issues ratio, stale branches.
    Score: 100 - (open_issues/total_issues * 50) - (stale_branches * 5).
    """
    total_issues = len(issues) if issues else 1
    open_issues = sum(1 for i in issues if i.get("state") == "open")
    open_ratio = open_issues / total_issues

    cutoff = datetime.utcnow() - timedelta(days=STALE_BRANCH_DAYS)
    stale = 0
    for b in branches:
        d = b.get("last_commit_date")
        if not d:
            continue
        d_naive = d.replace(tzinfo=None) if getattr(d, "tzinfo", None) else d
        if d_naive < cutoff:
            stale += 1

    score = 100 - (open_ratio * 50) - (stale * 5)
    score = max(0, min(100, score))
    return {
        "score": round(score, 1),
        "open_issues": open_issues,
        "total_issues": total_issues,
        "stale_branches": stale,
        "total_branches": len(branches),
        "flag": "red" if score < 40 else ("yellow" if score < 70 else "green"),
    }


# ---------------------------------------------------------------------------
# Analysis: Contributor Health
# ---------------------------------------------------------------------------


def analyze_contributors(contributors: list) -> dict:
    """
    Burnout signal: if one person has > 70% of commits, flag.
    Returns score, distribution, and flag.
    """
    if not contributors:
        return {"score": 100, "distribution": [], "flag": "green", "burnout_risk": False}

    df = pd.DataFrame(contributors)
    total = df["contributions"].sum()
    if total == 0:
        return {"score": 100, "distribution": df.to_dict("records"), "flag": "green", "burnout_risk": False}

    df["pct"] = (df["contributions"] / total * 100).round(1)
    max_pct = df["pct"].max()
    burnout = max_pct > 70
    score = 100 if not burnout else max(0, 100 - (max_pct - 70))
    return {
        "score": round(min(100, score), 1),
        "distribution": df[["login", "contributions", "pct"]].to_dict("records"),
        "flag": "red" if burnout else ("yellow" if max_pct > 50 else "green"),
        "burnout_risk": burnout,
        "total_commits": int(total),
    }


# ---------------------------------------------------------------------------
# Analysis: Community Sentiment (Hugging Face)
# ---------------------------------------------------------------------------

_sentiment_pipeline = None


def get_sentiment_pipeline():
    """Lazy-load Hugging Face sentiment pipeline (distilbert)."""
    global _sentiment_pipeline
    if _sentiment_pipeline is None:
        from transformers import pipeline
        _sentiment_pipeline = pipeline(
            "sentiment-analysis",
            model=SENTIMENT_MODEL,
            truncation=True,
            max_length=512,
        )
    return _sentiment_pipeline


def run_sentiment_on_text(text: str) -> Optional[dict]:
    """Run sentiment on a single text. Returns {label, score} or None."""
    if not text or not text.strip():
        return None
    try:
        pipe = get_sentiment_pipeline()
        out = pipe(text[:2000], truncation=True, max_length=512)
        if out:
            return {"label": out[0]["label"].upper(), "score": out[0]["score"]}
    except Exception:
        pass
    return None


def analyze_sentiment(issues: list, comments: list) -> dict:
    """
    Toxicity = (negative count / total) * 100.
    Negative = label NEGATIVE and score > 0.7.
    Flag if > 30%.
    """
    texts = []
    for i in issues:
        if i.get("body"):
            texts.append(i["body"])
    for c in comments:
        if c.get("body"):
            texts.append(c["body"])

    if not texts:
        return {"score": 100, "negative_pct": 0, "total": 0, "flag": "green", "negative_count": 0}

    negative_count = 0
    total = 0
    for t in texts[:100]:  # limit to 100 texts for speed
        r = run_sentiment_on_text(t)
        if r:
            total += 1
            if "NEGATIVE" in r["label"] and r["score"] > 0.7:
                negative_count += 1

    if total == 0:
        return {"score": 100, "negative_pct": 0, "total": 0, "flag": "green", "negative_count": 0}

    negative_pct = (negative_count / total) * 100
    score = max(0, 100 - negative_pct)
    return {
        "score": round(score, 1),
        "negative_pct": round(negative_pct, 1),
        "total": total,
        "negative_count": negative_count,
        "flag": "red" if negative_pct > 30 else ("yellow" if negative_pct > 15 else "green"),
    }


# ---------------------------------------------------------------------------
# Overall Health & AI Suggestions
# ---------------------------------------------------------------------------


def overall_health(security: dict, code_quality: dict, contributors: dict, sentiment: dict) -> float:
    """Overall health = average of the four scores."""
    return round(
        (security["score"] + code_quality["score"] + contributors["score"] + sentiment["score"]) / 4.0,
        1,
    )


def generate_suggestions(
    security: dict,
    code_quality: dict,
    contributors: dict,
    sentiment: dict,
) -> list:
    """Rule-based AI suggestions for the repo."""
    suggestions = []
    if security["vuln_count"] > 5:
        suggestions.append(("High number of dependency vulnerabilities. Consider running Dependabot and updating packages.", "error"))
    elif security["vuln_count"] > 0:
        suggestions.append(("Some dependency alerts open. Review and patch when possible.", "warning"))

    if code_quality["stale_branches"] > 3:
        suggestions.append(("Many stale branches. Consider archiving or deleting old branches.", "warning"))
    if code_quality["open_issues"] > 30 and code_quality["total_issues"] > 0:
        ratio = code_quality["open_issues"] / code_quality["total_issues"]
        if ratio > 0.7:
            suggestions.append(("High open-issue backlog. Consider triage or closing outdated issues.", "warning"))

    if contributors.get("burnout_risk"):
        suggestions.append(("One contributor has >70% of commits—burnout risk. Encourage broader participation.", "warning"))
    if contributors and len(contributors.get("distribution", [])) == 1:
        suggestions.append(("Single-contributor repo. Consider adding contribution guidelines to attract others.", "info"))

    if sentiment["negative_pct"] > 30:
        suggestions.append(("High negativity in issues/comments. Suggest adding mediation guidelines or a code of conduct.", "error"))
    elif sentiment["negative_pct"] > 15:
        suggestions.append(("Elevated negative sentiment. Consider community guidelines or moderation.", "warning"))

    if not suggestions:
        suggestions.append(("Repo health looks good. Keep maintaining issues and dependencies.", "success"))
    return suggestions


# ---------------------------------------------------------------------------
# Sample data fallback (when no token, for testing/demo)
# ---------------------------------------------------------------------------

def get_sample_data(repo_full_name: str = "owner/repo") -> dict:
    """
    Return fake repo data in the same shape as fetch_repo_data (and extended).
    Use when GITHUB_TOKEN is not set so the app is testable.
    """
    from types import SimpleNamespace
    repo = SimpleNamespace(
        full_name=repo_full_name,
        html_url=f"https://github.com/{repo_full_name}",
    )
    base = datetime.utcnow()
    issues = []
    for i in range(1, 21):
        st = "open" if i % 2 else "closed"
        issues.append({
            "number": i, "state": st, "title": f"Issue {i}", "body": "Sample body.",
            "created_at": base - timedelta(days=i * 2), "user": "alice", "is_pull": False,
            "closed_at": None if st == "open" else base - timedelta(days=i), "updated_at": base - timedelta(days=i),
        })
    return {
        "repo": repo,
        "issues": issues,
        "comments": [
            {"issue_number": 1, "body": "Looks good.", "user": "bob", "created_at": base},
            {"issue_number": 2, "body": "This is frustrating.", "user": "alice", "created_at": base},
        ] * 5,
        "contributors": [
            {"login": "alice", "contributions": 75},
            {"login": "bob", "contributions": 20},
            {"login": "carol", "contributions": 5},
        ],
        "vuln_alerts": [],
        "branches": [
            {"name": "main", "last_commit_date": base},
            {"name": "dev", "last_commit_date": base - timedelta(days=10)},
            {"name": "old", "last_commit_date": base - timedelta(days=100)},
        ],
        "error": None,
        "commit_dates": [base - timedelta(days=j) for j in range(30)],
        "pulls": [
            {"state": "closed", "created_at": base - timedelta(days=10), "updated_at": base - timedelta(days=5), "merged_at": base - timedelta(days=5), "merged": True, "merged_by": "alice"},
            {"state": "open", "created_at": base - timedelta(days=2), "updated_at": base, "merged_at": None, "merged": False, "merged_by": None},
        ] * 5,
        "releases": [{"published_at": base - timedelta(days=45)}],
        "root_files": [{"name": "README.md"}, {"name": "LICENSE"}],
        "workflows_count": 1,
        "stargazers_count": 100,
        "forks_count": 10,
        "license_obj": SimpleNamespace(spdx_id="MIT", key="mit"),
        "first_response_by_issue": {1: base - timedelta(days=1)},
    }
