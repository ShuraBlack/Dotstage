"""GitHub repository status from the REST API (public repos need no token).

Data: <id>.repo, <id>.ci ("success" / "failure" / "running" / "" = no runs), <id>.ci_color,
<id>.ci_name (workflow of the latest run on the default branch), <id>.open_prs, <id>.open_issues,
<id>.stars. GitHub's open_issues_count includes pull requests; open_issues is that count minus
open_prs (from the search API).
"""

from __future__ import annotations

import asyncio
from typing import Any, ClassVar
from urllib.parse import quote

from pydantic import Field, SecretStr, model_validator

API = "https://api.github.com"
COLORS = {"success": "#3ddc97", "failure": "#ff4d4d", "running": "#ffb224", "": "#5a616c"}


def ci_state(runs: Any) -> tuple[str, str]:
    """/actions/runs answer -> (state, workflow name) of the newest run."""
    items = runs.get("workflow_runs") if isinstance(runs, dict) else None
    if not items or not isinstance(items[0], dict):
        return "", ""
    run = items[0]
    if run.get("status") != "completed":
        state = "running"  # queued, in_progress, waiting, ...
    elif run.get("conclusion") in ("success", "neutral", "skipped"):
        state = "success"
    else:
        state = "failure"  # failure, cancelled, timed_out, action_required, ...
    return state, str(run.get("name") or "")


def setup(api) -> None:
    @api.register_service("github")
    class GitHubService(api.Service):
        """Status of one repository: repo, ci, ci_color, ci_name, open_prs, open_issues, stars."""

        help: ClassVar = {
            "en": 'Status of a GitHub repository: the latest Actions run on the default branch, open '
              'pull requests and issues, stars.\n\n- **Repository:** `owner/name`, e.g. '
              '`ShuraBlack/Dotstage`.\n- **Token:** only for private repositories or a shorter '
              'interval. Create a [fine-grained token](https://github.com/settings/personal-access-tokens) '
              'with read access to *Metadata*, *Actions*, *Issues* and *Pull requests*.\n- Without a '
              'token GitHub allows 60 requests per hour; one fetch needs 3, so keep the interval at '
              '5 minutes.\n\nValues: `{github.ci}` (success, failure, running), `{github.ci_color}`, '
              '`{github.open_prs}`, `{github.open_issues}`, `{github.stars}`. Template: **GitHub**.',
            "de": 'Status eines GitHub-Repositorys: der letzte Actions-Lauf auf dem Standard-Branch, '
              'offene Pull Requests und Issues, Sterne.\n\n- **Repository:** `besitzer/name`, z. B. '
              '`ShuraBlack/Dotstage`.\n- **Token:** nur für private Repositorys oder ein kürzeres '
              'Intervall. Einen [Fine-grained '
              'Token](https://github.com/settings/personal-access-tokens) mit Lesezugriff auf '
              '*Metadata*, *Actions*, *Issues* und *Pull requests* erstellen.\n- Ohne Token erlaubt '
              'GitHub 60 Anfragen pro Stunde; ein Abruf braucht 3, also das Intervall bei 5 Minuten '
              'lassen.\n\nWerte: `{github.ci}` (success, failure, running), `{github.ci_color}`, '
              '`{github.open_prs}`, `{github.open_issues}`, `{github.stars}`. Vorlage: **GitHub**.',
        }

        # goes into URLs. owner: letters, digits, "-"; name: also "." and "_", but not only dots
        repo: str = Field("ShuraBlack/Dotstage", pattern=r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]*[A-Za-z0-9_-][A-Za-z0-9._-]*$",
                          description="owner/name")
        token: SecretStr = Field(SecretStr(""), description="optional, for private repositories")
        interval: float = Field(300, ge=60)  # 60 requests/hour without a token

        @model_validator(mode="after")
        def _rate_limit(self):
            if not self.token.get_secret_value() and self.interval < 180:
                self.interval = 180  # without a token GitHub allows 60 requests an hour, a fetch takes 3
            return self

        async def fetch(self) -> dict[str, Any]:
            headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
            if self.token.get_secret_value():
                headers["Authorization"] = f"Bearer {self.token.get_secret_value()}"
            info = await api.get_json(f"{API}/repos/{self.repo}", headers)
            branch = quote(str(info.get("default_branch") or "main"), safe="")
            runs, prs = await asyncio.gather(
                api.get_json(f"{API}/repos/{self.repo}/actions/runs?branch={branch}&per_page=1", headers),
                api.get_json(f"{API}/search/issues?q=repo:{self.repo}+type:pr+state:open&per_page=1", headers),
            )
            ci, name = ci_state(runs)
            open_prs = int(prs.get("total_count") or 0)
            return {
                "repo": str(info.get("full_name") or self.repo),
                "ci": ci, "ci_color": COLORS[ci], "ci_name": name,
                "open_prs": open_prs,
                "open_issues": max(0, int(info.get("open_issues_count") or 0) - open_prs),
                "stars": int(info.get("stargazers_count") or 0),
            }
