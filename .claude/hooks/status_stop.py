#!/usr/bin/env python3
"""Claude Code Stop hook: remind the session to update STATUS.md.

Part of Handbook/status-kit. The master copy lives in the Handbook repository;
`status-kit/install.sh` copies it into each app's repository. Edit it there.

It asks once for each new state of the repository: if the session has changed
files or made commits since it started and STATUS.md hasn't changed, Claude is
asked to update it. If Claude decides nothing needs updating and stops again,
it isn't asked again until something else changes.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

REASON = (
    "Before you finish: this session has changed the repository, but STATUS.md hasn't been "
    "updated. Update it on this branch (your row under In progress, Next, Waiting on Chris, "
    "Recently done), then commit and push it with your work. If nothing in it needs to change, "
    "say so in one line and stop. This reminder won't repeat until something else changes."
)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if data.get("stop_hook_active"):
        return
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    state_file = os.path.join(tempfile.gettempdir(),
                              f"claude-status-{data.get('session_id', 'unknown')}.json")
    try:
        with open(state_file) as f:
            state = json.load(f)
    except Exception:
        return  # the SessionStart hook didn't run; don't guess

    def git(*args):
        try:
            r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=15)
            return r.returncode, r.stdout
        except Exception:
            return 1, ""

    code, head = git("rev-parse", "HEAD")
    if code != 0:
        return
    head = head.strip()
    _, porcelain = git("status", "--porcelain")
    porcelain = porcelain.strip()
    lines = [l for l in porcelain.splitlines() if l.split() and l.split()[-1] != "STATUS.md"]
    tree = hashlib.sha1("\n".join(lines).encode()).hexdigest()

    # Changed since the session started: new commits, or different uncommitted changes.
    changed = head != state.get("head") or tree != state.get("tree")
    status_now = file_hash(os.path.join(root, "STATUS.md"))
    if not changed or status_now != state.get("status"):
        return

    fingerprint = hashlib.sha1((head + porcelain).encode()).hexdigest()
    if state.get("reminded") == fingerprint:
        return
    state["reminded"] = fingerprint
    try:
        with open(state_file, "w") as f:
            json.dump(state, f)
    except OSError:
        return  # can't record the reminder, so don't risk repeating it

    print(json.dumps({"decision": "block", "reason": REASON}))


def file_hash(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError:
        return "none"


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
