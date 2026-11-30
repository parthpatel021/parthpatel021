"""Refresh the public stats in the profile README."""

import json
import os
import re
from base64 import b64encode
from dataclasses import dataclass
from html import escape, unescape
from pathlib import Path
from string import Template
from urllib.parse import urlencode
from urllib.request import Request, urlopen


USERNAME = "parthpatel021"
GITHUB = "https://github.com"
GITHUB_API = "https://api.github.com"
COMMIT_QUERY = f"author:{USERNAME}"
PULL_REQUEST_QUERY = f"{COMMIT_QUERY} is:pr is:public"
MARKETPLACE = "https://marketplace.visualstudio.com/items?itemName=ParthPatel."
EXTENSIONS = {
    "sheet-viewer": "Sheet Viewer",
    "odoo-dev-kit": "Odoo Dev Kit",
    "md-preview": "Markdown Preview",
}
ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
SCENE = ROOT / "assets" / "profile" / "cosmic-profile.svg"
AVATAR = SCENE.with_name("avatar.png")
STATS_DIR = Path("assets/stats")
SCENE_TEMPLATE = Path(__file__).with_name("cosmic-profile.svg")
STATS_TEMPLATE = SCENE_TEMPLATE.with_name("stats-card.svg")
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
    commits = search_count("commits", COMMIT_QUERY)
    contributions = page_count(
        f"{GITHUB}/users/{USERNAME}/contributions",
        r"([0-9][0-9,]*)\s+contributions?\s+in the last year",
    )
    repos = github_api(f"/users/{USERNAME}")["public_repos"]
    pull_requests = search_count("issues", PULL_REQUEST_QUERY)
    installs = {
        extension: page_count(
            MARKETPLACE + extension,
            r'<span class="installs-text"[^>]*>\s*([0-9][0-9,]*)\s+installs?\s*</span>',
        )
        for extension in EXTENSIONS
    }
    return ProfileStats(commits, contributions, repos, pull_requests, installs)


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    count: int
    url: str

    @property
    def description(self):
        return f"{self.label}: {self.count:,}"

    @property
    def asset(self):
        return STATS_DIR / f"{self.key}.svg"


def metric_rows(stats):
    profile = f"{GITHUB}/{USERNAME}"
    commit_search = urlencode({"q": COMMIT_QUERY, "type": "commits"})
    pr_search = urlencode({"q": PULL_REQUEST_QUERY, "type": "pullrequests"})
    return {
        "activity": (
            Metric("commits", "Commits", stats.commits, f"{GITHUB}/search?{commit_search}"),
            Metric("contributions", "Contributions (12 months)", stats.contributions, f"{profile}?tab=overview"),
            Metric("repos", "Repos", stats.repos, f"{profile}?tab=repositories"),
            Metric("pull-requests", "Pull requests", stats.pull_requests, f"{GITHUB}/search?{pr_search}"),
        ),
        "installs": (
            Metric("total-installs", "Total installs", stats.total_installs, "https://marketplace.visualstudio.com/publishers/ParthPatel"),
            *(Metric(extension, name, stats.installs[extension], MARKETPLACE + extension)
              for extension, name in EXTENSIONS.items()),
        ),
    }


def render_stats(rows):
    def linked_row(metrics):
        cards = [
            f'  <a href="{escape(metric.url)}"><img src="{metric.asset.as_posix()}" '
            f'alt="{escape(metric.description)}" width="24%"></a>'
            for metric in metrics
        ]
        return "\n".join(["<p>", *cards, "</p>"])

    return "\n\n".join([linked_row(rows["activity"]), "### Downloads & installs", linked_row(rows["installs"])])


def render_artwork(rows):
    portrait = b64encode(AVATAR.read_bytes()).decode("ascii")
    hero = Template(SCENE_TEMPLATE.read_text(encoding="utf-8"))
    artwork = {SCENE: hero.substitute(avatar=portrait)}
    card_template = Template(STATS_TEMPLATE.read_text(encoding="utf-8"))
    for metrics in rows.values():
        for index, metric in enumerate(metrics):
            artwork[ROOT / metric.asset] = card_template.substitute(
                description=escape(metric.description),
                label=escape(metric.label),
                value=f"{metric.count:,}",
                delay=index * 80,
            )
    return artwork


def main():
    readme = README.read_text(encoding="utf-8")
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("The README must have exactly one pair of profile stats markers")
    before, block = readme.split(START, 1)
    _, after = block.split(END, 1)
    rows = metric_rows(fetch_stats())
    updated = f"{before}{START}\n{render_stats(rows)}\n{END}{after}"
    artwork = render_artwork(rows)
    if updated != readme:
        README.write_text(updated, encoding="utf-8", newline="\n")
    for path, svg in artwork.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != svg:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(svg, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
