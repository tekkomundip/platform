#!/usr/bin/env python3
"""Make GitHub match the project registry (ADR 0020). Run by .github/workflows/reconcile.yml.

For every active project in projects/*.yaml it makes sure that:
1. the team exists (GitHub team `team`, created empty; the lecturer or TA adds the students),
2. the repo tekkomundip/<year>-<name> exists (created from tekkomundip/template-app),
3. the team has write access, and nobody but org owners has admin (admins can delete the ruleset),
4. the ruleset `main: reviewed changes only` is in place and unchanged,
5. the CI/CD stubs in .github/workflows are the template's.

Idempotent: a second run changes nothing. It only adds or restores, never deletes a repo, a team or a member.
Token: GH_TOKEN (the lab GitHub App's installation token in CI; any org-owner token works for a manual run).
`--dry-run` prints what it would change. Exit 1 if any project could not be reconciled.
"""
import base64
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

import yaml

ORG = "tekkomundip"
TEMPLATE = f"{ORG}/template-app"
STUBS = [".github/workflows/ci.yml", ".github/workflows/promote.yml", ".github/workflows/rollback.yml"]
RULESET_NAME = "main: reviewed changes only"
API = "https://api.github.com"


class GitHubError(Exception):
    pass


def gh(method: str, path: str, body=None, ok404=False, accept="application/vnd.github+json"):
    req = urllib.request.Request(API + path, method=method,
                                 data=None if body is None else json.dumps(body).encode())
    req.add_header("Authorization", f"Bearer {os.environ['GH_TOKEN']}")
    req.add_header("Accept", accept)
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        if e.code == 404 and ok404:
            return None
        raise GitHubError(f"{method} {path}: HTTP {e.code} {e.read().decode()[:300]}") from None


def desired_ruleset(app_id: str | None) -> dict:
    bypass = [{"actor_id": None, "actor_type": "OrganizationAdmin", "bypass_mode": "pull_request"}]
    if app_id:  # the lab App restores the stubs on main directly
        bypass.append({"actor_id": int(app_id), "actor_type": "Integration", "bypass_mode": "always"})
    return {
        "name": RULESET_NAME, "target": "branch", "enforcement": "active",
        "bypass_actors": bypass,
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "allowed_merge_methods": ["squash", "merge"], "dismiss_stale_reviews_on_push": True,
                "require_code_owner_review": False, "require_last_push_approval": True,
                "required_approving_review_count": 1, "required_review_thread_resolution": False}},
            {"type": "required_status_checks", "parameters": {
                "do_not_enforce_on_create": False, "required_status_checks": [{"context": "gate"}],
                "strict_required_status_checks_policy": False}},
        ],
    }


def ruleset_differs(have: dict, want: dict) -> bool:
    if any(have.get(k) != want[k] for k in ("target", "enforcement", "conditions")):
        return True
    norm = lambda actors: sorted((a.get("actor_type"), a.get("actor_id"), a.get("bypass_mode")) for a in actors)
    if norm(have.get("bypass_actors", [])) != norm(want["bypass_actors"]):
        return True
    have_rules = {r["type"]: r.get("parameters", {}) for r in have.get("rules", [])}
    for rule in want["rules"]:
        params = have_rules.get(rule["type"])
        if params is None or any(params.get(k) != v for k, v in rule.get("parameters", {}).items()):
            return True
    return False


class Reconciler:
    def __init__(self, dry_run: bool, app_id: str | None):
        self.dry, self.app_id = dry_run, app_id
        self.owners = {m["login"] for m in gh("GET", f"/orgs/{ORG}/members?role=admin&per_page=100")}
        self.stubs = {p: self.file(TEMPLATE, p)[0] for p in STUBS}

    def act(self, log: list, what: str, fn):
        log.append(("would " if self.dry else "") + what)
        if not self.dry:
            fn()

    def file(self, repo: str, path: str):
        f = gh("GET", f"/repos/{repo}/contents/{path}", ok404=True)
        return (base64.b64decode(f["content"]).decode(), f["sha"]) if f else (None, None)

    def project(self, p: dict) -> list[str]:
        log: list[str] = []
        name, year, team = p["name"], p["year"], p["team"]
        repo = f"{ORG}/{year}-{name}"

        if gh("GET", f"/orgs/{ORG}/teams/{team}", ok404=True) is None:
            self.act(log, f"create team {team} (empty: add the students at https://github.com/orgs/{ORG}/teams/{team})",
                     lambda: gh("POST", f"/orgs/{ORG}/teams", {
                         "name": team, "privacy": "closed",
                         "description": f"Team of project {name} ({repo})"}))

        if gh("GET", f"/repos/{repo}", ok404=True) is None:
            def create():
                gh("POST", f"/repos/{TEMPLATE}/generate", {
                    "owner": ORG, "name": f"{year}-{name}", "private": False,
                    "description": f"LABSE team project {name}: https://dev.labse.ce.undip.ac.id/{name}/"})
                for _ in range(30):  # the copy is asynchronous
                    if self.file(repo, STUBS[0])[0] is not None:
                        return
                    time.sleep(2)
                raise GitHubError(f"{repo} was created but its files did not appear in 60 s")
            self.act(log, f"create repo {repo} from {TEMPLATE}", create)
            if self.dry:
                return log  # nothing below can be inspected yet

        # Without this media type GitHub answers 204 with no body, and the role is unknown.
        perm = gh("GET", f"/orgs/{ORG}/teams/{team}/repos/{repo}", ok404=True,
                  accept="application/vnd.github.repository+json")
        if self.dry and perm is None and log and log[0].startswith("would create team"):
            log.append(f"would give team {team} write access")
        elif perm is None or perm.get("role_name") not in ("write", "maintain"):
            self.act(log, f"give team {team} write access",
                     lambda: gh("PUT", f"/orgs/{ORG}/teams/{team}/repos/{repo}", {"permission": "push"}))

        for c in gh("GET", f"/repos/{repo}/collaborators?affiliation=direct&per_page=100"):
            if c.get("role_name") == "admin" and c["login"] not in self.owners:
                self.act(log, f"lower {c['login']} from admin to write (admins can delete the ruleset)",
                         lambda login=c["login"]: gh("PUT", f"/repos/{repo}/collaborators/{login}",
                                                     {"permission": "push"}))

        want = desired_ruleset(self.app_id)
        found = [r for r in gh("GET", f"/repos/{repo}/rulesets?includes_parents=false")
                 if r["name"] == RULESET_NAME]
        if not found:
            self.act(log, f"add ruleset '{RULESET_NAME}'", lambda: gh("POST", f"/repos/{repo}/rulesets", want))
        else:
            have = gh("GET", f"/repos/{repo}/rulesets/{found[0]['id']}")
            if ruleset_differs(have, want):
                self.act(log, f"restore ruleset '{RULESET_NAME}'",
                         lambda: gh("PUT", f"/repos/{repo}/rulesets/{found[0]['id']}", want))

        for path, content in self.stubs.items():
            have, sha = self.file(repo, path)
            if have != content:
                body = {"message": f"ci: restore {path} from {TEMPLATE} (ADR 0020)",
                        "content": base64.b64encode(content.encode()).decode()}
                if sha:
                    body["sha"] = sha
                self.act(log, f"restore {path}", lambda b=body, p=path: gh("PUT", f"/repos/{repo}/contents/{p}", b))
        return log


def main() -> int:
    dry = "--dry-run" in sys.argv
    files = sorted(glob.glob("projects/*.yaml"))
    r = Reconciler(dry, os.environ.get("APP_ID") or None)
    failed, lines = 0, []
    for path in files:
        p = yaml.safe_load(open(path))
        try:
            log = r.project(p)
            lines.append(f"- **{p['name']}**: " + ("; ".join(log) if log else "in place"))
        except GitHubError as e:
            failed += 1
            lines.append(f"- **{p['name']}**: FAILED: {e}")
            print(f"::error file={path}::{e}")
    report = f"Reconciled {len(files)} project(s){' (dry run)' if dry else ''}, {failed} failed\n\n" + "\n".join(lines)
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(report + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
