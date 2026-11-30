#!/usr/bin/env python3
"""Generate a GitHub stats card (SVG) that counts commits in forks, private repos and on every branch.

Env: GH_TOKEN (classic PAT with `repo` + `read:org`), GH_USER, OUT (output path).
Stdlib only, so it runs on a bare GitHub Actions runner.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from html import escape

TOKEN = os.environ["GH_TOKEN"]
USER = os.environ.get("GH_USER", "danielrafailov")
OUT = os.environ.get("OUT", "github-stats.svg")
API = "https://api.github.com"


def get(url):
    """GET a URL, following Link pagination; yields each JSON page."""
    while url:
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-stats-card",
        })
        try:
            with urllib.request.urlopen(req) as r:
                body = json.load(r)
                link = r.headers.get("Link", "")
        except urllib.error.HTTPError as e:
            # 409 = empty repo, 404/451 = gone or blocked; skip quietly.
            if e.code in (404, 409, 451):
                return
            raise
        yield body
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = m.group(1) if m else None


def all_items(url):
    for page in get(url):
        yield from page


def search_count(q):
    url = f"{API}/search/issues?q={urllib.parse.quote(q)}&per_page=1"
    return next(get(url))["total_count"]


def main():
    repos = list(all_items(
        f"{API}/user/repos?affiliation=owner,collaborator,organization_member&per_page=100"))

    shas = set()
    contributed = set()
    for repo in repos:
        name = repo["full_name"]
        before = len(shas)
        for br in all_items(f"{API}/repos/{name}/branches?per_page=100"):
            q = urllib.parse.urlencode({"sha": br["name"], "author": USER, "per_page": 100})
            for c in all_items(f"{API}/repos/{name}/commits?{q}"):
                shas.add(c["sha"])
        if len(shas) > before:
            contributed.add(name)
        print(f"{name}: +{len(shas) - before}", file=sys.stderr)

    stats = [
        ("Total Stars Earned", sum(r["stargazers_count"] for r in repos
                                   if r["owner"]["login"] == USER and not r["fork"])),
        ("Total Commits", len(shas)),
        ("Total PRs", search_count(f"author:{USER} type:pr")),
        ("Total Issues", search_count(f"author:{USER} type:issue")),
        ("Contributed to", len(contributed)),
    ]
    print(stats, file=sys.stderr)

    with open(OUT, "w") as f:
        f.write(render(stats))


def render(stats):
    # Colors match github-readme-stats' "dark" theme so it sits next to the other cards.
    w, row, top = 340, 25, 55
    h = top + row * len(stats) + 10
    rows = "".join(
        f'<g transform="translate(25,{top + i * row})">'
        f'<circle cx="5" cy="-4" r="4" fill="#79ff97"/>'
        f'<text x="20" class="label">{escape(label)}:</text>'
        f'<text x="{w - 50}" class="value" text-anchor="end">{value:,}</text></g>'
        for i, (label, value) in enumerate(stats)
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(USER)}'s GitHub Stats">
<style>
  .title {{ font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif; fill: #fff; }}
  .label, .value {{ font: 600 14px 'Segoe UI', Ubuntu, Sans-Serif; fill: #9f9f9f; }}
  .value {{ fill: #fff; }}
</style>
<rect x="0.5" y="0.5" rx="4.5" width="{w - 1}" height="{h - 1}" fill="#151515" stroke="#e4e2e2" stroke-opacity="1"/>
<text x="25" y="35" class="title">Daniel Rafailov's GitHub Stats</text>
{rows}
</svg>
'''


if __name__ == "__main__":
    main()
