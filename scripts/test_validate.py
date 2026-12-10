#!/usr/bin/env python3
"""Regression tests for validate.py. Each case is a registry file and the fix its error must point to.

The cases marked "seen" are real mistakes made while onboarding teams (2026-12-09/10).
Run: python scripts/test_validate.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
from validate import validate  # noqa: E402

# (file name, content, substrings every error for that file must contain together; [] = valid)
CASES = [
    ("hello.yaml", "name: hello\nyear: 2026\nrepo: tekkomundip/2026-hello\nteam: xx\n", []),
    # seen: registry file before the team repo existed. Valid since ADR 0020: the reconciler creates the repo.
    ("rtk.yaml", "name: rtk\nyear: 2026\nrepo: tekkomundip/2026-rtk\nteam: 2026-rtk\n", []),
    ("team.yaml", "name: team\nyear: 2026\nrepo: tekkomundip/2026-team\nteam: Kelompok 3\n",
     ["team slug", "`team: 2026-team`"]),
    # seen: repo without the year
    ("abc.yaml", "name: abc\nyear: 2026\nrepo: tekkomundip/abc\nteam: xx\n",
     ["repo must be 'tekkomundip/2026-abc'", "set `repo: tekkomundip/2026-abc`"]),
    # seen: one project pointing at another project's repo
    ("rtk-joe.yaml", "name: rtk-joe\nyear: 2026\nrepo: tekkomundip/2026-rtk-test\nteam: xx\n",
     ["set `name: rtk-test`", "rtk-test.yaml"]),
    # seen: name changed, file name not
    ("nkls-test.yaml", "name: nkls\nyear: 2026\nrepo: tekkomundip/2026-nkls\nteam: xx\n",
     ["Rename the file to projects/nkls.yaml", "set `name: nkls-test`"]),
    ("api.yaml", "name: api\nyear: 2026\nrepo: tekkomundip/2026-api\nteam: xx\n", ["reserved"]),
    ("Bad_Name.yaml", "name: Bad_Name\nyear: 2026\nrepo: tekkomundip/2026-Bad_Name\nteam: xx\n", ["a-z0-9"]),
    ("noyear.yaml", "name: noyear\nyear: '26'\nrepo: tekkomundip/26-noyear\nteam: xx\n", ["4-digit"]),
    ("extra.yaml", "name: extra\nyear: 2026\nrepo: tekkomundip/2026-extra\nteam: xx\nowner: y\n", ["unknown keys"]),
    ("partial.yaml", "name: partial\n", ["missing keys", "hello.yaml"]),
]


def main() -> int:
    failed = 0
    for fname, body, expect in CASES:
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/projects")
            path = f"{d}/projects/{fname}"
            open(path, "w").write(body)
            errors = validate([path])
        joined = " | ".join(errors)
        if not expect:
            ok = not errors
        else:
            ok = bool(errors) and all(s in joined for s in expect)
        print(f"{'ok  ' if ok else 'FAIL'} {fname}: {joined or 'valid'}")
        failed += not ok
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
