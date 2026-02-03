"""
RepoRx - AI-Powered Repo Health Check Dashboard
Main Streamlit app: sidebar, data fetch, analysis, and dashboard UI.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from utils import (
    fetch_repo_data_extended,
    get_sample_data,
    analyze_security,
    analyze_code_quality,
    analyze_contributors,
    analyze_sentiment,
    overall_health,
    generate_suggestions,
)
from compute_metrics import compute_all_metrics
from history import save_scan, get_history, get_deltas, get_series_for_graph, get_past_scan_for_deltas
from prescriptions import generate_prescriptions

# ---------------------------------------------------------------------------
# Page config & theme
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="RepoRx - Repo Health Dashboard",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS for color-coded metrics and polish
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .metric-good { color: #00C853 !important; }
    .metric-warning { color: #FFD600 !important; }
    .metric-bad { color: #FF1744 !important; }
    .stProgress > div > div { background: linear-gradient(90deg, #FF1744, #FFD600, #00C853); }
    .big-score { font-size: 2.5rem; font-weight: 700; text-align: center; }
    div[data-testid="stExpander"] { border-radius: 8px; }
    /* Section tab row: wrap onto two rows, no horizontal overflow */
    [data-testid="stTabs"] {
        max-width: 100% !important;
        overflow: visible !important;
    }
    [data-testid="stTabs"] > div:first-child,
    [data-testid="stTabs"] > div:first-child > div,
    [data-testid="stTabs"] [data-baseweb="tab-list"] {
        flex-wrap: wrap !important;
        overflow: visible !important;
        max-width: 100% !important;
        gap: 0.25rem 0.5rem;
    }
    [data-testid="stTabs"] [role="tablist"] {
        flex-wrap: wrap !important;
        overflow: visible !important;
    }
    /* Resize Contributor Dynamics button text so it fits on one line */
    [id*="repox_contrib_dyn"] p, [id*="repox_contrib_dyn"] button {
        font-size: 0.75rem !important;
        line-height: 1.2 !important;
    }
</style>
""", unsafe_allow_html=True)


def flag_color(flag: str) -> str:
    """Return hex color for flag: green, yellow, red."""
    return {"green": "#00C853", "yellow": "#FFD600", "red": "#FF1744"}.get(flag, "#888")


def apply_theme(dark: bool) -> None:
    """Apply dark or light theme via query params (Streamlit doesn't support runtime theme switch natively)."""
    # Streamlit theme is set at run; we only store preference for display hints
    pass


# ---------------------------------------------------------------------------
# Session state init
# ---------------------------------------------------------------------------
if "repo_data" not in st.session_state:
    st.session_state.repo_data = None
if "repo_name" not in st.session_state:
    st.session_state.repo_name = None
if "analysis" not in st.session_state:
    st.session_state.analysis = None
if "suggestions" not in st.session_state:
    st.session_state.suggestions = None
if "pending_demo" not in st.session_state:
    st.session_state.pending_demo = None
if "extended_metrics" not in st.session_state:
    st.session_state.extended_metrics = None
if "prescriptions" not in st.session_state:
    st.session_state.prescriptions = None
if "repox_section" not in st.session_state:
    st.session_state.repox_section = "sec"


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("🩺 RepoRx")
    st.caption("AI-Powered Repo Health Check")
    repo_input = st.text_input(
        "Repository",
        value=st.session_state.repo_name or "owner/repo",
        placeholder="e.g. octocat/Hello-World",
        help="Enter GitHub repo as owner/repo",
    )
    scan_clicked = st.button("🔍 Scan Repo", type="primary", use_container_width=True)
    demo_clicked = st.button("📋 Load demo data", use_container_width=True, help="Use sample data when no GITHUB_TOKEN")
    dark_mode = st.checkbox("Enable Dark Mode", value=False, help="Prefer dark theme (restart with theme in URL for full effect)")
    st.divider()
    st.caption("Uses GITHUB_TOKEN from .env. Rate limits apply.")
    st.caption("**V1.0a**")


# ---------------------------------------------------------------------------
# Run scan on button click
# ---------------------------------------------------------------------------
if scan_clicked and repo_input and repo_input.strip():
    repo_full_name = repo_input.strip()
    with st.spinner("Fetching repo data and running analysis..."):
        data = fetch_repo_data_extended(repo_full_name)
        if data.get("error"):
            st.session_state.repo_data = None
            st.session_state.repo_name = None
            st.session_state.analysis = None
            st.session_state.suggestions = None
            st.session_state.extended_metrics = None
            st.session_state.prescriptions = None
            st.error(data["error"])
            if "No GITHUB_TOKEN" in (data["error"] or ""):
                st.info("Use **Load demo data** to try the dashboard with sample data.")
        else:
            st.session_state.repo_data = data
            st.session_state.repo_name = repo_full_name
            sec = analyze_security(data.get("vuln_alerts") or [])
            cq = analyze_code_quality(data.get("issues") or [], data.get("branches") or [])
            contrib = analyze_contributors(data.get("contributors") or [])
            sent = analyze_sentiment(data.get("issues") or [], data.get("comments") or [])
            st.session_state.analysis = {"security": sec, "code_quality": cq, "contributors": contrib, "sentiment": sent}
            st.session_state.suggestions = generate_suggestions(sec, cq, contrib, sent)
            past_90 = get_past_scan_for_deltas(repo_full_name, 90)
            metrics = compute_all_metrics(
                data, repo_full_name,
                open_issues_90d_ago=past_90.get("open_issues") if past_90 else None,
                stars_past=past_90.get("stars") if past_90 else None,
                forks_past=past_90.get("forks") if past_90 else None,
            )
            save_scan(repo_full_name, metrics)
            st.session_state.extended_metrics = metrics
            st.session_state.prescriptions = generate_prescriptions(
                metrics, get_deltas(repo_full_name, metrics, 30), get_deltas(repo_full_name, metrics, 90)
            )
    st.rerun()

if demo_clicked:
    # Store intent in session state so it survives rerun; demo loads in the block below
    st.session_state.pending_demo = (repo_input or "owner/repo").strip() or "owner/repo"
    st.rerun()

# Load demo when pending (after button click triggered rerun)
if st.session_state.pending_demo is not None:
    repo_full_name = st.session_state.pending_demo
    st.session_state.pending_demo = None
    with st.spinner("Loading demo data..."):
        try:
            data = get_sample_data(repo_full_name)
            sec = analyze_security(data.get("vuln_alerts") or [])
            cq = analyze_code_quality(data.get("issues") or [], data.get("branches") or [])
            contrib = analyze_contributors(data.get("contributors") or [])
            sent = analyze_sentiment(data.get("issues") or [], data.get("comments") or [])
            st.session_state.repo_data = data
            st.session_state.repo_name = repo_full_name
            st.session_state.analysis = {"security": sec, "code_quality": cq, "contributors": contrib, "sentiment": sent}
            st.session_state.suggestions = generate_suggestions(sec, cq, contrib, sent)
            metrics = compute_all_metrics(data, repo_full_name)
            save_scan(repo_full_name, metrics)
            st.session_state.extended_metrics = metrics
            st.session_state.prescriptions = generate_prescriptions(metrics, None, None)
            st.rerun()
        except Exception as e:
            st.error(f"Failed to load demo: {e}")
            st.exception(e)


# ---------------------------------------------------------------------------
# Main content: header
# ---------------------------------------------------------------------------
st.markdown(
    '<p style="text-align: center; font-size: clamp(1.25rem, 3vw, 2rem); font-weight: 600;">🩺 AI-Powered GitHub Repo Health Dashboard</p>',
    unsafe_allow_html=True,
)
st.caption("Scan a repository to see security, code quality, contributor health, and community sentiment.")

data = st.session_state.repo_data
analysis = st.session_state.analysis
suggestions = st.session_state.suggestions
repo_name = st.session_state.repo_name
extended_metrics = st.session_state.extended_metrics
prescriptions_list = st.session_state.prescriptions

if not data or not analysis:
    st.info("👆 Enter a repo (e.g. `owner/repo`) in the sidebar and click **Scan Repo** to start.")
    st.stop()

repo = data["repo"]
overall = overall_health(
    analysis["security"],
    analysis["code_quality"],
    analysis["contributors"],
    analysis["sentiment"],
)
# Extended overall (pillar-based) when available
overall_pillar = (extended_metrics or {}).get("overall_score")
if overall_pillar is None:
    overall_pillar = overall

# ---------------------------------------------------------------------------
# Overall score + progress (existing + pillar when available)
# ---------------------------------------------------------------------------
c1, c2, c3 = st.columns([1, 2, 1])
with c2:
    st.metric("Overall Health", f"{overall}/100", delta_color="normal")
    st.progress(overall / 100.0)
    if extended_metrics is not None:
        st.caption(f"Pillar-based overall: **{overall_pillar}/100**")
    st.caption(f"Repository: **{repo.full_name}**")

# ---------------------------------------------------------------------------
# RepoRx Prescription (Phase 5)
# ---------------------------------------------------------------------------
if prescriptions_list:
    with st.expander("📋 RepoRx Prescription", expanded=True):
        for rec in prescriptions_list:
            st.markdown(f"- {rec}")

# ---------------------------------------------------------------------------
# AI Suggestions expander (existing)
# ---------------------------------------------------------------------------
with st.expander("💡 AI Suggestions", expanded=False):
    for msg, level in (suggestions or []):
        if level == "error":
            st.error(msg)
        elif level == "warning":
            st.warning(msg)
        elif level == "info":
            st.info(msg)
        else:
            st.success(msg)

# ---------------------------------------------------------------------------
# Section navigation: two rows of tabs so the menu fits on screen without overflow
# ---------------------------------------------------------------------------
REPOX_SECTIONS = [
    ("sec", "🔒 Security"),
    ("cq", "📊 Code Quality"),
    ("contrib", "👥 Contributors"),
    ("comm", "💬 Community"),
    ("trends", "📈 Trends"),
    ("act", "⚡ Activity"),
    ("resp", "⏱ Responsiveness"),
    ("backlog", "📦 Backlog & Risk"),
    ("hygiene", "🧹 Hygiene"),
    ("contrib_dyn", "👤 Dynamics"),
]
current = st.session_state.repox_section
# Row 1: first 5 sections
cols1 = st.columns(5)
for i, (key, label) in enumerate(REPOX_SECTIONS[:5]):
    with cols1[i]:
        if st.button(label, key=f"repox_{key}", type="primary" if current == key else "secondary", use_container_width=True):
            st.session_state.repox_section = key
            st.rerun()
# Row 2: last 5 sections
cols2 = st.columns(5)
for i, (key, label) in enumerate(REPOX_SECTIONS[5:]):
    with cols2[i]:
        if st.button(label, key=f"repox_{key}", type="primary" if current == key else "secondary", use_container_width=True):
            st.session_state.repox_section = key
            st.rerun()

# ----- Content for selected section -----
if current == "sec":
    sec = analysis["security"]
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Security Score", f"{sec['score']}/100", help="Based on dependency vulnerability alerts")
        st.caption(f"Open vulnerability alerts: **{sec['vuln_count']}**")
    with col2:
        color = flag_color(sec["flag"])
        st.markdown(f"<p class='big-score' style='color:{color}'>{sec['score']}</p>", unsafe_allow_html=True)
    if sec["flag"] == "red":
        st.error("High number of dependency vulnerabilities. Consider Dependabot and updates.")
    elif sec["flag"] == "yellow":
        st.warning("Some dependency alerts open. Review when possible.")
    else:
        st.success("No critical vulnerability alerts.")
    with st.expander("Raw vulnerability data"):
        vulns = data.get("vuln_alerts") or []
        if vulns:
            try:
                rows = []
                for i, v in enumerate(vulns):
                    rows.append({
                        "id": getattr(v, "id", getattr(v, "number", i)),
                        "state": getattr(v, "state", "—"),
                        "severity": getattr(v, "severity", "—"),
                    })
                st.dataframe(pd.DataFrame(rows), use_container_width=True)
            except Exception:
                st.write(f"{len(vulns)} alert(s). Enable dependency graph for details.")
        else:
            st.write("No vulnerability alerts (or dependency graph not enabled).")

elif current == "cq":
    cq = analysis["code_quality"]
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Code Quality Score", f"{cq['score']}/100", help="Open issues ratio + stale branches")
    with col2:
        st.metric("Open Issues", cq["open_issues"], delta=f"of {cq['total_issues']} total")
    with col3:
        st.metric("Stale Branches (>90d)", cq["stale_branches"], delta=f"of {cq['total_branches']} branches")
    if cq["flag"] == "red":
        st.error("Low code quality score: high open-issue ratio or many stale branches.")
    elif cq["flag"] == "yellow":
        st.warning("Moderate code quality. Consider triage and branch cleanup.")
    else:
        st.success("Code quality looks good.")
    # Bar: issues state distribution
    issues = data.get("issues") or []
    if issues:
        df_issues = pd.DataFrame(issues)
        state_counts = df_issues["state"].value_counts()
        fig = px.bar(x=state_counts.index, y=state_counts.values, labels={"x": "State", "y": "Count"}, title="Issues by State")
        st.plotly_chart(fig, use_container_width=True)
    with st.expander("Raw issues (sample)"):
        if issues:
            st.dataframe(pd.DataFrame(issues)[["number", "state", "title", "user"]].head(30), use_container_width=True)
        else:
            st.write("No issues fetched.")

elif current == "contrib":
    contrib = analysis["contributors"]
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Contributor Health Score", f"{contrib['score']}/100", help="Burnout signal if one person >70% commits")
    with col2:
        total_commits = contrib.get("total_commits", 0)
        st.metric("Total Commits (contributors)", total_commits, delta=f"{len(contrib.get('distribution', []))} contributors")
    if contrib.get("burnout_risk"):
        st.error("One contributor has >70% of commits—burnout risk.")
    elif contrib.get("distribution"):
        st.success("Commit distribution is balanced.")
    dist = contrib.get("distribution") or []
    if dist:
        df_contrib = pd.DataFrame(dist)
        fig = px.pie(df_contrib, values="contributions", names="login", title="Commit distribution by contributor")
        st.plotly_chart(fig, use_container_width=True)
        with st.expander("Contributor table"):
            st.dataframe(df_contrib, use_container_width=True)
    else:
        st.info("No contributor data.")

elif current == "comm":
    sent = analysis["sentiment"]
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Community Sentiment Score", f"{sent['score']}/100", help="Based on negativity in issues/comments")
    with col2:
        st.metric("Negative (%)", f"{sent['negative_pct']}%", delta=f"of {sent['total']} texts analyzed")
    with col3:
        st.metric("Negative Count", sent["negative_count"], help="High-confidence negative sentiment")
    if sent["flag"] == "red":
        st.error("High negativity. Consider code of conduct or mediation guidelines.")
    elif sent["flag"] == "yellow":
        st.warning("Elevated negative sentiment in recent discussions.")
    else:
        st.success("Community sentiment is positive.")
    # Simple trend: show sentiment score as gauge
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=sent["score"],
        domain={"x": [0, 1], "y": [0, 1]},
        title={"text": "Sentiment score"},
        gauge={"axis": {"range": [0, 100]}, "bar": {"color": flag_color(sent["flag"])}},
    ))
    st.plotly_chart(fig, use_container_width=True)
    with st.expander("Sample comments/issues used"):
        comments = data.get("comments") or []
        if comments:
            st.dataframe(pd.DataFrame(comments)[["issue_number", "user", "body"]].head(20), use_container_width=True)
        else:
            st.write("No comments fetched.")

elif current == "trends":
    st.subheader("📈 Health trends over time")
    st.caption("Run scans periodically to build history. Graphs update as new scans are added.")
    if repo_name and extended_metrics:
        graph_keys = [
            ("overall_score", "Overall Health Score"),
            ("activity_score", "Activity Score"),
            ("responsiveness_score", "Responsiveness Score"),
            ("open_issues", "Open Issues Count"),
            ("open_prs", "Open PR Count"),
            ("stars", "Stars"),
        ]
        for key, title in graph_keys:
            dates, values = get_series_for_graph(repo_name, key, limit=50)
            if len(dates) >= 1 and len(values) >= 1:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=dates, y=values, mode="lines+markers", name=title))
                fig.update_layout(title=title, xaxis_title="Scan date", yaxis_title="Value", height=280)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.caption(f"**{title}**: Not enough history yet. Run more scans to see trends.")
    else:
        st.info("Scan a repo to see trends. History builds over time.")

elif current == "act":
    m = extended_metrics or {}
    st.subheader("⚡ Activity & momentum")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Commits (7d)", m.get("commits_7d", "—"))
        st.metric("Commits (30d)", m.get("commits_30d", "—"))
        st.metric("Commits (90d)", m.get("commits_90d", "—"))
    with col2:
        st.metric("Issues opened (30d)", m.get("issues_opened_30", "—"))
        st.metric("Issues closed (30d)", m.get("issues_closed_30", "—"))
        st.metric("Days since last commit", m.get("days_since_last_commit", "—"))
    with col3:
        st.metric("Days since last release", m.get("days_since_last_release", "—"))
        st.metric("Avg release cadence (days)", m.get("avg_release_cadence_days", "—"))
        st.metric("Activity score", f"{m.get('activity_score', '—')}/100")
    with st.expander("PR activity"):
        st.metric("PRs opened (30d)", m.get("prs_opened_30", "—"))
        st.metric("PRs merged (30d)", m.get("prs_merged_30", "—"))

elif current == "resp":
    m = extended_metrics or {}
    st.subheader("⏱ Responsiveness")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Median time to first response (h)", m.get("median_time_to_first_response_hours", "—"))
        st.metric("Median time to close issues (h)", m.get("median_time_to_close_issues_hours", "—"))
        st.metric("Median time to merge PRs (h)", m.get("median_time_to_merge_prs_hours", "—"))
    with col2:
        st.metric("% issues closed (90d)", f"{m.get('pct_issues_closed_90d', '—')}%")
        st.metric("% PRs merged (90d)", f"{m.get('pct_prs_merged_90d', '—')}%")
        st.metric("Responsiveness score", f"{m.get('responsiveness_score', '—')}/100")

elif current == "backlog":
    m = extended_metrics or {}
    st.subheader("📦 Backlog & risk")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Open issues", m.get("open_issues", "—"))
        st.metric("Open PRs", m.get("open_prs", "—"))
        st.metric("Stale issues (>60d)", m.get("stale_issues_count", "—"))
        st.metric("Stale PRs (>60d)", m.get("stale_prs_count", "—"))
    with col2:
        st.metric("Backlog trend", m.get("backlog_growth_trend", "—") or "—")
        st.metric("Vulnerabilities", m.get("vuln_count", "—"))
        st.metric("Risk score", f"{m.get('risk_score', '—')}/100")

elif current == "hygiene":
    m = extended_metrics or {}
    st.subheader("🧹 Project hygiene")
    st.metric("Hygiene score", f"{m.get('hygiene_score', '—')}/100")
    file_keys = [
        ("README.md", "has_readme"),
        ("LICENSE", "has_license"),
        ("CONTRIBUTING.md", "has_contributing"),
        ("CODE_OF_CONDUCT.md", "has_code_of_conduct"),
        ("SECURITY.md", "has_security"),
        ("CHANGELOG.md", "has_changelog"),
    ]
    for label, key in file_keys:
        val = m.get(key, False)
        st.caption(f"{'✅' if val else '❌'} {label}")
    st.caption(f"License: **{m.get('license_type', '—')}**")
    st.caption(f"GitHub Actions workflows: **{'Yes' if m.get('github_actions_present') else 'No'}**")

elif current == "contrib_dyn":
    m = extended_metrics or {}
    st.subheader("👤 Contributor dynamics")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Unique contributors (90d)", m.get("unique_contributors_90d", "—"))
        st.metric("% commits by top contributor", f"{m.get('pct_commits_top_contributor', '—')}%")
        st.metric("Active maintainers (merging PRs)", m.get("active_maintainers", "—"))
    with col2:
        st.metric("External contributors", m.get("external_contributors", "—"))
        st.metric("Core contributors", m.get("core_contributors", "—"))
        st.metric("Community score", f"{m.get('community_score', '—')}/100")
    with st.expander("Community signals"):
        st.metric("Stars", m.get("stars", "—"))
        st.metric("Forks", m.get("forks", "—"))
        st.metric("Issue participation (unique commenters)", m.get("issue_participation_count", "—"))

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
fc1, fc2, fc3 = st.columns(3)
with fc2:
    if repo and repo.html_url:
        st.markdown(f"[🔗 View on GitHub]({repo.html_url})")
    if st.button("🔄 Refresh data"):
        st.session_state.repo_data = None
        st.session_state.analysis = None
        st.session_state.suggestions = None
        st.session_state.extended_metrics = None
        st.session_state.prescriptions = None
        st.rerun()
