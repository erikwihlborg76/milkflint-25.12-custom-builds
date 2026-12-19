#!/usr/bin/env python3
"""Print the tag of the latest published MilkFlint release."""

import json
import sys
from itertools import count
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

RELEASES_URL = "https://api.github.com/repos/OddBlueDog/openwrt/releases"
PAGE_SIZE = 100


def fetch(path):
    request = Request(RELEASES_URL + path, headers={"Accept": "application/vnd.github+json"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def is_published_milkflint(release):
    return (
        release["tag_name"].startswith("milkflint-")
        and not release["draft"]
        and bool(release["published_at"])
    )


def published_releases():
    for page in count(1):
        releases = fetch(f"?per_page={PAGE_SIZE}&page={page}")
        yield from filter(is_published_milkflint, releases)
        if len(releases) < PAGE_SIZE:
            return


def latest_tag():
    try:
        release = fetch("/latest")
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        if is_published_milkflint(release) and not release["prerelease"]:
            return release["tag_name"]

    release = max(published_releases(), key=lambda item: (item["published_at"], item["id"]), default=None)
    if release is None:
        raise ValueError("No published MilkFlint release found")
    return release["tag_name"]


if __name__ == "__main__":
    try:
        print(latest_tag())
    except (URLError, TimeoutError, ValueError, KeyError) as error:
        sys.exit(f"Could not resolve the latest MilkFlint release: {error}")
