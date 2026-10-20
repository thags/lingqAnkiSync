"""Choose the next patch release tag from the repository's version tags."""

import re
import subprocess


VERSION_TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\Z")


def next_release_tag(tags: list[str], head_tags: list[str]) -> str:
    versions = [
        tuple(map(int, match.groups()))
        for tag in tags
        if (match := VERSION_TAG.fullmatch(tag))
    ]
    if any(VERSION_TAG.fullmatch(tag) for tag in head_tags):
        return ""
    if not versions:
        return "v0.1.0"
    major, minor, patch = max(versions)
    return f"v{major}.{minor}.{patch + 1}"


def git_tags(*args: str) -> list[str]:
    output = subprocess.run(
        ["git", "tag", *args], check=True, capture_output=True, text=True
    ).stdout
    return output.splitlines()


if __name__ == "__main__":
    print(next_release_tag(git_tags("--list"), git_tags("--points-at", "HEAD")))
