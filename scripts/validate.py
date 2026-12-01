#!/usr/bin/env python3
"""Validate the project registry (projects/*.yaml). Run by CI on every PR.

Rules (ADR 0014):
- required keys: name, year, repo, team; no other keys
- name: lowercase a-z0-9-, 3 to 30 chars, starts with a letter, no trailing or double hyphen
- name is unique across active and archived projects and is not a reserved path of the landing page
- file name is <name>.yaml
- repo is tekkomundip/<year>-<name> and exists on GitHub
"""
import glob
import json
import os
import re
import sys
import urllib.request

import yaml

ORG = "tekkomundip"
NAME_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
# Top-level paths owned by the landing page (repo tekkomundip/www) or reserved for the platform.
RESERVED = {"assets", "robots.txt", "env.js", "version.json", "index.html", "favicon.ico",
            "api", "admin", "argocd", "grafana", "healthz", "static", "www", "platform"}
KEYS = {"name", "year", "repo", "team"}


def repo_exists(repo: str) -> bool:
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}")
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r).get("full_name", "").lower() == repo.lower()
    except Exception:
        return False


def main() -> int:
    errors: list[str] = []
    seen: dict[str, str] = {}
    files = sorted(glob.glob("projects/*.yaml") + glob.glob("projects/archived/*.yaml"))
    for path in files:
        try:
            p = yaml.safe_load(open(path))
        except yaml.YAMLError as e:
            errors.append(f"{path}: invalid YAML: {e}")
            continue
        if not isinstance(p, dict):
            errors.append(f"{path}: must be a mapping")
            continue
        missing, extra = KEYS - p.keys(), p.keys() - KEYS
        if missing:
            errors.append(f"{path}: missing keys {sorted(missing)}")
            continue
        if extra:
            errors.append(f"{path}: unknown keys {sorted(extra)}")
        name, year, repo = str(p["name"]), p["year"], str(p["repo"])
        if not (3 <= len(name) <= 30 and NAME_RE.match(name)):
            errors.append(f"{path}: name '{name}' must be 3-30 chars of a-z0-9 and single hyphens, starting with a letter")
        if name in RESERVED:
            errors.append(f"{path}: name '{name}' is reserved")
        if os.path.basename(path) != f"{name}.yaml":
            errors.append(f"{path}: file must be named {name}.yaml")
        if not (isinstance(year, int) and 2020 <= year <= 2100):
            errors.append(f"{path}: year must be a 4-digit integer")
        if name in seen:
            errors.append(f"{path}: name '{name}' already used by {seen[name]}")
        seen[name] = path
        expected = f"{ORG}/{year}-{name}"
        if repo != expected:
            errors.append(f"{path}: repo must be '{expected}' (got '{repo}')")
        elif "/archived/" not in path and not repo_exists(repo):
            errors.append(f"{path}: repo {repo} not found or not visible")
    for e in errors:
        print(f"::error::{e}")
    print(f"{len(files)} project file(s), {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
