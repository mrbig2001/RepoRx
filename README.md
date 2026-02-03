# RepoRx

GitHub repository health diagnostics with scoring, insights, and trends.

RepoRx is a local web app that scans a GitHub repository and displays a health dashboard: security, code quality, contributor health, community sentiment, activity, responsiveness, hygiene, and risk. It includes trend graphs over time and plain-English prescriptions.

## Features

- **Metrics**: Security (vulnerability alerts), code quality (issues, stale branches), contributors (burnout signals), community sentiment (issue/comment tone), activity (commits, releases), responsiveness (time to first response, close/merge), hygiene (README, LICENSE, SECURITY.md, etc.), backlog & risk.
- **Trend graphs**: Overall health, activity, responsiveness, open issues, open PRs, stars over time (line charts from local scan history).
- **Prescriptions**: Plain-English recommendations based on weak or declining metrics (e.g. “Issue response times are on the slower side — consider triaging weekly.”).
- **Pillar scoring**: Activity, Responsiveness, Hygiene, Community, Risk; overall score 0–100 (weighted). Scores can degrade when trends worsen.
- **Local history**: Scan results stored locally (SQLite); no cloud. Compare current vs previous scan and 30/90-day deltas.

## Installation

1. **Clone the repo**
   ```bash
   git clone https://github.com/YOUR_USERNAME/RepoRx.git
   cd RepoRx
   ```

2. **Create a virtual environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

## Running RepoRx

```bash
streamlit run app.py
```

Open the URL shown (e.g. `http://localhost:8501`). Enter a repo as `owner/repo` in the sidebar and click **Scan Repo**. Use **Load demo data** to try the dashboard without a token.

## Auth setup

- **Optional**: Set the `GITHUB_TOKEN` environment variable (or put it in a `.env` file) for authenticated GitHub API access.
- **Without a token**: RepoRx runs with unauthenticated limits (60 requests/hour). Use **Load demo data** to explore the UI; for real scans, a [Personal Access Token](https://github.com/settings/tokens) is recommended (scopes: `public_repo` or `repo` for private repos).
- Copy `.env.example` to `.env` and set `GITHUB_TOKEN=your_token_here` if you use a token.

## Example usage

```bash
# With venv activated
streamlit run app.py
# In the UI: enter e.g. octocat/Hello-World, click Scan Repo
```

## Scope / Philosophy

RepoRx measures **repository signals** (activity, responsiveness, hygiene, community, risk) and **trends over time**. It does **not** evaluate code correctness, test coverage, or static analysis; it focuses on health indicators from the GitHub API and local scan history.

## Project structure

- `app.py` — Streamlit UI (sidebar, section nav, charts, prescriptions).
- `utils.py` — GitHub API fetches, base analysis, sample data.
- `metrics_ext.py` — Extended metrics (one function per metric).
- `compute_metrics.py` — Metric computation and pillar scoring.
- `history.py` — Local SQLite storage for scan history.
- `scoring.py` — Pillar-based scoring.
- `prescriptions.py` — Plain-English recommendations.
- `requirements.txt` — Pip dependencies.
- `.env.example` — Template for `GITHUB_TOKEN`.

## Screenshots

*(Add screenshots of the dashboard here if desired.)*

## License

MIT. See [LICENSE](LICENSE).
