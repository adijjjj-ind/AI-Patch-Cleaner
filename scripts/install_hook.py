#!/usr/bin/env python3
"""Install the AI-Patch-Cleaner pre-commit guard into the current repo's
.git/hooks (non-destructive).

The hook calls this skill's precommit_check.py by absolute path, so it works
even when the skill lives outside the project being committed. An existing
pre-commit hook is backed up to pre-commit.apc-bak (use --force to overwrite).
Run inside the target git repository: python <skill>/scripts/install_hook.py
"""
import os
import shutil
import subprocess
import sys

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(SKILL_DIR, "precommit_check.py").replace("\\", "/")
HOOK = f"""#!/bin/sh
# AI-Patch-Cleaner pre-commit guard (installed)
python "{CHECK}"
"""


def main() -> int:
    res = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    root = res.stdout.strip()
    if not root:
        print("Not a git repository. cd into your project first.")
        return 1
    dest = os.path.join(root, ".git", "hooks", "pre-commit")
    force = "--force" in sys.argv
    if os.path.exists(dest) and not force:
        bak = dest + ".apc-bak"
        if os.path.exists(bak):
            print("pre-commit already exists and a backup is present; "
                  "re-run with --force to overwrite.")
            return 1
        shutil.copy2(dest, bak)
        print(f"Existing pre-commit backed up to {bak}")
    with open(dest, "w", encoding="utf-8", newline="\n") as fp:
        fp.write(HOOK)
    os.chmod(dest, 0o755)
    print(f"Installed AI-Patch-Cleaner guard -> {dest}\n"
          "Commits with new band-aid risks are now blocked (APC_WARN=1 to warn only).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
