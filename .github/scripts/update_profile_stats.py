"""Refresh the public stats in the profile README."""

import json
import os
import re
from base64 import b64encode
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from string import Template
from urllib.parse import urlencode
from urllib.request import Request, urlopen


USERNAME = "parthpatel021"
GITHUB = "https://github.com"
GITHUB_API = "https://api.github.com"
PROFILE = f"{GITHUB}/{USERNAME}"
MARKETPLACE = "https://marketplace.visualstudio.com/items?itemName=ParthPatel."
EXTENSIONS = {
    "sheet-viewer": "Sheet Viewer",
    "odoo-dev-kit": "Odoo Dev Kit",
    "md-preview": "Markdown Preview",
}
README = Path(__file__).resolve().parents[2] / "README.md"
SCENE = README.parent / "assets" / "cosmic-profile.svg"
AVATAR = SCENE.with_name("avatar.png")
SCENE_TEMPLATE = Path(__file__).with_name("cosmic-profile.svg")
START = "<!-- profile-stats:start -->"
END = "<!-- profile-stats:end -->"


def fetch(url, headers=None):
    request = Request(url, headers={"User-Agent": f"{USERNAME}-profile-stats", **(headers or {})})
    with urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8")


def github_api(path):
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    return json.loads(fetch(GITHUB_API + path, headers))


def search_count(resource, query):
    params = urlencode({"q": query, "per_page": 1})
    result = github_api(f"/search/{resource}?{params}")
    if result["incomplete_results"]:
        raise ValueError(f"GitHub returned an incomplete {resource} count")
    return result["total_count"]


def page_count(url, pattern):
    match = re.search(pattern, unescape(fetch(url)))
    if match is None:
        raise ValueError(f"Could not find the counter on {url}")
    return int(match[1].replace(",", ""))


@dataclass(frozen=True)
class ProfileStats:
    commits: int
    contributions: int
    repos: int
    pull_requests: int
    installs: dict[str, int]

    @property
    def total_installs(self):
        return sum(self.installs.values())


def fetch_stats():
    commit_query = f"author:{USERNAME}"
    pr_query = f"{commit_query} is:pr is:public"
    commits = search_count("commits", commit_query)
    contributions = page_count(
        f"{GITHUB}/users/{USERNAME}/contributions",
        r"([0-9][0-9,]*)\s+contributions?\s+in the last year",
    )
    repos = github_api(f"/users/{USERNAME}")["public_repos"]
    pull_requests = search_count("issues", pr_query)
    installs = {
        extension: page_count(
            MARKETPLACE + extension,
            r'<span class="installs-text"[^>]*>\s*([0-9][0-9,]*)\s+installs?\s*</span>',
        )
        for extension in EXTENSIONS
    }
    return ProfileStats(commits, contributions, repos, pull_requests, installs)


def render_stats(stats):
    commit_query = f"author:{USERNAME}"
    pr_query = f"{commit_query} is:pr is:public"
    commit_search = urlencode({"q": commit_query, "type": "commits"})
    pr_search = urlencode({"q": pr_query, "type": "pullrequests"})
    install_rows = [
        f"| [{name}]({MARKETPLACE}{extension}) | **{stats.installs[extension]:,}** |"
        for extension, name in EXTENSIONS.items()
    ]

    return "\n".join(
        [
            "| Metric | Count |",
            "| :--- | ---: |",
            f"| [Total public commits indexed by GitHub]({GITHUB}/search?{commit_search}) | **{stats.commits:,}** |",
            f"| [GitHub contributions in the last 12 months]({PROFILE}#contribution-activity) | **{stats.contributions:,}** |",
            f"| [Public repositories]({PROFILE}?tab=repositories) | **{stats.repos:,}** |",
            f"| [Public pull requests opened]({GITHUB}/search?{pr_search}) | **{stats.pull_requests:,}** |",
            f"| VS Code Marketplace installs across three extensions | **{stats.total_installs:,}** |",
            "",
            "### Downloads & installs",
            "",
            "| VS Code extension | Installs |",
            "| :--- | ---: |",
            *install_rows,
            "",
            "<sub>Refreshed daily by GitHub Actions. Marketplace counts unique installations per extension and excludes updates.</sub>",
        ]
    )


def render_scene(stats):
    return Template(SCENE_TEMPLATE.read_text(encoding="utf-8")).substitute(
        avatar=b64encode(AVATAR.read_bytes()).decode("ascii"),
        commits=f"{stats.commits:,}",
        contributions=f"{stats.contributions:,}",
        repos=f"{stats.repos:,}",
        pull_requests=f"{stats.pull_requests:,}",
        total_installs=f"{stats.total_installs:,}",
        **{key.replace("-", "_"): f"{value:,}" for key, value in stats.installs.items()},
    )


def main():
    readme = README.read_text(encoding="utf-8")
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("The README must have exactly one pair of profile stats markers")
    before, stats_block = readme.split(START, 1)
    _, after = stats_block.split(END, 1)
    stats = fetch_stats()
    updated = f"{before}{START}\n{render_stats(stats)}\n{END}{after}"
    scene = render_scene(stats)
    if updated != readme:
        README.write_text(updated, encoding="utf-8", newline="\n")
    if not SCENE.is_file() or SCENE.read_text(encoding="utf-8") != scene:
        SCENE.write_text(scene, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
