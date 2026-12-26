"""Builds README.md (the GitHub profile page) from the GitHub API.

Needs GH_TOKEN. The repository is public, and so are its Actions logs:
never request or print names of private repositories.

Rule: nothing may show that commits happen Monday to Friday, 07:00-17:00
Vienna time. No clock times, weekdays, dates of activity or graphs.
"""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGIN = "Barokai"
ROOT = Path(__file__).resolve().parent.parent

# Public projects shown under "Things you can try": repo, title, link, text.
PROJECTS = [
    ("synthwave", "Synthwave Background Studio", "https://barokai.github.io/synthwave/",
     "animated backgrounds that react to music"),
    ("MRT-viewer", "MRI viewer", "https://barokai.github.io/MRT-viewer/",
     "DICOM images in the browser, nothing gets uploaded"),
    ("email-signature-builder", "Email signature builder",
     "https://barokai.github.io/email-signature-builder/", "live preview, German and English"),
    ("linkedin-banner-generator", "LinkedIn banner generator",
     "https://barokai.github.io/linkedin-banner-generator/", "animated particles, PNG/JPG export"),
    ("psnpapp", "PSNPapp", "https://github.com/Barokai/psnpapp/releases/latest",
     "unofficial Android app for PSNProfiles"),
    ("open-scad-models", "OpenSCAD models", "https://barokai.github.io/open-scad-models/",
     "3D-printable parts with interactive guides"),
]


def is_working_hours(moment):
    """True for Monday to Friday, 07:00 up to and including 17:00 in Vienna."""
    utc = moment.astimezone(timezone.utc)

    def last_sunday(month):
        day = datetime(utc.year, month, 31, 1, tzinfo=timezone.utc)
        return day - timedelta(days=(day.weekday() + 1) % 7)

    # EU summer time, computed here because Windows Python has no tz database.
    summer = last_sunday(3) <= utc < last_sunday(10)
    local = utc + timedelta(hours=2 if summer else 1)
    return local.weekday() < 5 and 7 * 60 <= local.hour * 60 + local.minute <= 17 * 60


def api(path, body=None, optional=False):
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Authorization": "Bearer " + os.environ["GH_TOKEN"],
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-readme",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if optional and error.code == 404:
            return None
        sys.exit(f"GitHub API request failed with status {error.code}")


def graphql(query):
    result = api("graphql", {"query": query})
    if "errors" in result:
        sys.exit("GraphQL query failed")
    return result["data"]


def figures():
    data = graphql("""{
      viewer {
        createdAt
        pullRequests { totalCount }
        public: repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
          nodes { name description homepageUrl isFork isArchived primaryLanguage { name } releases { totalCount } latestRelease { tagName } }
        }
        private: repositories(first: 100, ownerAffiliations: OWNER, privacy: PRIVATE) {
          totalCount
          nodes { primaryLanguage { name } }
        }
      }
    }""")["viewer"]
    if data["private"]["totalCount"] == 0:
        sys.exit("The token sees no private repositories; refusing to publish wrong totals")
    return data


def recently_active(repos, count=3):
    """Public repos ordered by their latest commit outside working hours."""
    latest = []
    for repo in repos:
        if repo["isArchived"] or repo["name"] == LOGIN:
            continue
        for item in api(f"repos/{LOGIN}/{repo['name']}/commits?author={LOGIN}&per_page=100"):
            moment = datetime.fromisoformat(item["commit"]["committer"]["date"].replace("Z", "+00:00"))
            if not is_working_hours(moment):
                latest.append((moment, repo["name"]))
                break
    return [name for _, name in sorted(latest, reverse=True)[:count]]


def readme_title(name):
    """First level-1 heading of the README, or the repo name."""
    readme = api(f"repos/{LOGIN}/{name}/readme", optional=True)
    if not readme:
        return name
    text = base64.b64decode(readme["content"]).decode("utf-8", "replace")
    text = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)  # "#" in code is no heading
    match = re.search(r"^#[ \t]+([^\n]+)$|<h1[^>]*>(.*?)</h1>", text, flags=re.M | re.S)
    if not match:
        return name
    title = match.group(1) or match.group(2)
    title = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", "", title)  # images and HTML
    title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)  # links: keep the text
    return " ".join(title.split()).strip("#*_` ") or name


def entry(repo, path="", note=""):
    """Title linking to the repo, then a note, its description and website."""
    line = f"[{readme_title(repo['name'])}](https://github.com/{LOGIN}/{repo['name']}{path}){note}"
    if repo["description"]:
        line += ": " + " ".join(repo["description"].split())
    if repo["homepageUrl"] and not repo["homepageUrl"].endswith(f"{repo['name']}{path}"):
        line += f" ([website]({repo['homepageUrl']}))"
    return line


def languages(repos):
    counts = {}
    for repo in repos:
        if repo["primaryLanguage"]:
            name = repo["primaryLanguage"]["name"]
            counts[name] = counts.get(name, 0) + 1
    return sorted(counts, key=lambda name: (-counts[name], name))


def render(data, active):
    repos = [repo for repo in data["public"]["nodes"] if repo["name"] != LOGIN]
    public = [repo for repo in repos if not repo["isFork"]]
    # Counted: own repos plus everything archived, archived forks included.
    counted = [repo for repo in repos if not repo["isFork"] or repo["isArchived"]]
    archived = sum(repo["isArchived"] for repo in counted)
    private = data["private"]
    names = {repo["name"] for repo in public}
    lines = [
        "<!-- Generated by scripts/build.py. Edit the script, not this file. -->",
        "",
        "### Hi, I'm Peter 👋",
        "",
        "Working in software development, located in Austria.",
        "",
        "#### Things you can try",
        "",
    ]
    lines += [f"- [{title}]({link}): {text}" for repo, title, link, text in PROJECTS if repo in names]
    if active:
        lines += ["", "#### Currently", ""]
        by_name = {repo["name"]: repo for repo in public}
        lines += [f"- {entry(by_name[name])}" for name in active]
    releases = [repo for repo in public if repo["latestRelease"]]
    if releases:
        lines += ["", "#### Releases", ""]
        for repo in releases:
            note = f" {repo['latestRelease']['tagName']} ({repo['releases']['totalCount']} releases so far)"
            lines.append(f"- {entry(repo, '/releases/latest', note)}")
    lines += [
        "",
        "#### In figures",
        "",
        "| | |",
        "| --- | --- |",
        f"| On GitHub since | {data['createdAt'][:4]} |",
        f"| Public repositories | {len(counted)}, {archived} of them archived |",
        f"| Private repositories | {private['totalCount']} |",
        f"| Pull requests | {data['pullRequests']['totalCount']} |",
        f"| Languages, public | {', '.join(languages(public))} |",
        f"| Languages, all | {len(languages(public + private['nodes']))} |",
        "",
        "Behind the private ones: home automation, infrastructure as code "
        "and family projects.",
        "",
        "#### Elsewhere",
        "",
        "[knittl-frank.at](https://knittl-frank.at)",
        "",
    ]
    return "\n".join(lines)


def main():
    assert is_working_hours(datetime(2026, 12, 21, 6, 0, tzinfo=timezone.utc))  # Mon 07:00
    assert not is_working_hours(datetime(2026, 12, 21, 5, 59, tzinfo=timezone.utc))
    assert is_working_hours(datetime(2026, 7, 6, 5, 0, tzinfo=timezone.utc))  # summer Mon 07:00
    assert not is_working_hours(datetime(2026, 12, 26, 11, 0, tzinfo=timezone.utc))  # Saturday
    data = figures()
    page = render(data, recently_active([repo for repo in data["public"]["nodes"] if not repo["isFork"]]))
    (ROOT / "README.md").write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
