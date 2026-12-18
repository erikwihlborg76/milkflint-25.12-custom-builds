#!/usr/bin/env python3
"""Verify and record the revisions installed by OpenWrt's feed manager."""

import subprocess
import sys
from pathlib import Path

print("feed\tcommit\tsource")
for line in Path(sys.argv[1]).read_text().splitlines():
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    kind, name, url, *_ = line.split()
    if kind not in ("src-git", "src-git-full"):
        sys.exit(f"Unsupported feed type for provenance: {kind} {name}")
    commit = subprocess.check_output(
        ["git", "-C", f"feeds/{name}", "rev-parse", "HEAD"], text=True
    ).strip()
    if "^" in url and commit != url.rsplit("^", 1)[1]:
        sys.exit(f"Feed {name} has unexpected commit {commit}")
    print(f"{name}\t{commit}\t{url}")
