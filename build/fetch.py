"""Fetch my public pull requests to other people's projects into build/patches.json.

Each patch is filed under the language it was actually written in, judged by the
files it changes. GitHub's own label is per repository, so it calls a C fix in Vim
"Vim Script" and a C++ fix in LLVM "LLVM".
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

USER = "thebrownhuman"
MIN_STARS = 1000
OUT = Path(__file__).with_name("patches.json")

LANGUAGE = {
    **dict.fromkeys("c h cc cpp cxx hpp hh hxx inl cu cl metal m mm".split(), "C / C++"),
    **dict.fromkeys("ts tsx mts cts js jsx mjs cjs vue svelte".split(), "TypeScript"),
    "rs": "Rust",
    "go": "Go",
    "java": "Java",
    "kt": "Kotlin",
    "py": "Python",
}
TEST_PATH = re.compile(
    r"(^|/)(tests?|testing|testdata|testdir|__tests__|spec|unittests?|fixtures)(/|$)"
    r"|[._-](test|spec)\.|(^|/)test_",
    re.I,
)
QUERY = """
query($q: String!, $after: String) {
  search(query: $q, type: ISSUE, first: 25, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest {
      number title url state createdAt mergedAt
      repository { nameWithOwner stargazerCount }
      files(first: 60) { nodes { path additions deletions } }
    } }
  }
}"""


def token():
    found = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    return found or subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def graphql(variables, auth):
    body = json.dumps({"query": QUERY, "variables": variables}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        body,
        {"Authorization": f"bearer {auth}", "User-Agent": "profile-readme"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.load(response)
            if "errors" not in payload:
                return payload["data"]["search"]
            error = payload["errors"]
        except (OSError, ValueError) as problem:
            error = problem
        time.sleep(2 * (attempt + 1))
    sys.exit(f"GitHub API failed: {error}")


def language(files):
    """The language with the most changed lines, ignoring tests unless that is all there is."""

    def top(candidates):
        lines = Counter()
        for file in candidates:
            name = LANGUAGE.get(file["path"].rsplit(".", 1)[-1].lower())
            if name:
                lines[name] += file["additions"] + file["deletions"]
        return lines.most_common(1)[0][0] if lines else None

    return top([f for f in files if not TEST_PATH.search(f["path"])]) or top(files) or "Other"


def main():
    auth, patches = token(), []
    for state in ("is:merged", "is:open"):
        after = None
        while True:
            query = f"author:{USER} is:pr is:public -user:{USER} {state}"
            page = graphql({"q": query, "after": after}, auth)
            for pr in page["nodes"]:
                if pr["repository"]["stargazerCount"] < MIN_STARS:
                    continue
                patches.append(
                    {
                        "repo": pr["repository"]["nameWithOwner"],
                        "stars": pr["repository"]["stargazerCount"],
                        "number": pr["number"],
                        "title": pr["title"],
                        "url": pr["url"],
                        "merged": pr["state"] == "MERGED",
                        "date": (pr["mergedAt"] or pr["createdAt"])[:10],
                        "language": language(pr["files"]["nodes"]),
                    }
                )
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
    if not patches:
        sys.exit("No patches returned; keeping the previous data.")
    patches.sort(key=lambda p: (p["repo"].lower(), p["number"]))
    # Star counts move every day. Rounding them keeps the daily run from committing noise.
    for patch in patches:
        patch["stars"] = round(patch["stars"], -3)
    OUT.write_text(json.dumps(patches, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    print(len(patches), "patches", dict(Counter(p["language"] for p in patches)))


if __name__ == "__main__":
    main()
