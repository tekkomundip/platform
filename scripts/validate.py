#!/usr/bin/env python3
"""Validate the project registry (projects/*.yaml). Run by CI on every PR.

Rules (ADR 0014):
- required keys: name, year, repo, team; no other keys
- name: lowercase a-z0-9-, 3 to 30 chars, starts with a letter, no trailing or double hyphen
- name is unique across active and archived projects and is not a reserved path of the landing page
- file name is <name>.yaml
- repo is tekkomundip/<year>-<name> and exists on GitHub

Every error says how to fix it: the people who onboard teams read these messages, not the ADR.
Tests: `python scripts/test_validate.py`.
"""
import glob
import json
import os
import re
import sys
import urllib.request
from typing import Callable

import yaml

ORG = "tekkomundip"
TEMPLATE = f"{ORG}/2026-hello"
NAME_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
REPO_RE = re.compile(rf"^{ORG}/(\d{{4}})-([a-z][a-z0-9-]*)$")
# Top-level paths owned by the landing page (repo tekkomundip/www) or reserved for the platform.
RESERVED = {"assets", "robots.txt", "env.js", "version.json", "index.html", "favicon.ico",
            "api", "admin", "argocd", "grafana", "healthz", "static", "www", "platform"}
KEYS = {"name", "year", "repo", "team"}


def github_repo_exists(repo: str) -> bool:
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}")
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r).get("full_name", "").lower() == repo.lower()
    except Exception:
        return False


def create_repo_url(year: int, name: str) -> str:
    owner, tmpl = TEMPLATE.split("/")
    return (f"https://github.com/new?template_owner={owner}&template_name={tmpl}"
            f"&owner={ORG}&name={year}-{name}&visibility=public")


def validate(files: list[str], repo_exists: Callable[[str], bool]) -> list[str]:
    errors: list[str] = []
    seen: dict[str, str] = {}
    for path in files:
        try:
            p = yaml.safe_load(open(path))
        except yaml.YAMLError as e:
            errors.append(f"{path}: invalid YAML: {e}")
            continue
        if not isinstance(p, dict):
            errors.append(f"{path}: must be a mapping. Copy projects/hello.yaml and change the values")
            continue
        missing, extra = KEYS - p.keys(), p.keys() - KEYS
        if missing:
            errors.append(f"{path}: missing keys {sorted(missing)}. Copy projects/hello.yaml and change the values")
            continue
        if extra:
            errors.append(f"{path}: unknown keys {sorted(extra)}. Allowed: name, year, repo, team")
        name, year, repo = str(p["name"]), p["year"], str(p["repo"])
        name_ok = 3 <= len(name) <= 30 and bool(NAME_RE.match(name))
        if not name_ok:
            errors.append(f"{path}: name '{name}' must be 3-30 chars of a-z0-9 and single hyphens, "
                          "starting with a letter. It becomes the URL path /<name>/")
        if name in RESERVED:
            errors.append(f"{path}: name '{name}' is reserved for the lab. Pick another name")
        file_stem = os.path.basename(path).removesuffix(".yaml")
        if file_stem != name:
            folder = "projects/archived/" if "/archived/" in path else "projects/"
            errors.append(f"{path}: the file name must match `name`. Rename the file to {folder}{name}.yaml, "
                          f"or set `name: {file_stem}`")
        if not (isinstance(year, int) and 2020 <= year <= 2100):
            errors.append(f"{path}: year must be a 4-digit integer, the academic year the project starts")
            continue
        if name in seen:
            errors.append(f"{path}: name '{name}' is already used by {seen[name]}. Names are never reused, "
                          "even after archiving")
        seen[name] = path
        expected = f"{ORG}/{year}-{name}"
        if repo != expected:
            hint = f"The repo is always {ORG}/<year>-<name>, so set `repo: {expected}`"
            m = REPO_RE.match(repo)
            if m and int(m.group(1)) == year and m.group(2) != name:
                hint += (f". If the team's repo really is {repo}, set `name: {m.group(2)}` "
                         f"and name the file {m.group(2)}.yaml instead")
            errors.append(f"{path}: repo must be '{expected}' (got '{repo}'). {hint}")
        elif "/archived/" not in path and name_ok and not repo_exists(repo):
            errors.append(f"{path}: repo {repo} not found or not visible. The team creates it from the "
                          f"template first, then this PR can pass: {create_repo_url(year, name)}")
    return errors


def main() -> int:
    files = sorted(glob.glob("projects/*.yaml") + glob.glob("projects/archived/*.yaml"))
    errors = validate(files, github_repo_exists)
    for e in errors:
        print(f"::error::{e}")
    print(f"{len(files)} project file(s), {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
