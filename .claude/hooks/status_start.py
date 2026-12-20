#!/usr/bin/env python3
"""Claude Code SessionStart hook: bring the session up to date and show STATUS.md.

Part of Handbook/status-kit. The master copy lives in the Handbook repository;
`status-kit/install.sh` copies it into each app's repository. Edit it there.

Whatever this prints is added to the session's context. It never fails the
session: any error just means less context.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

ACTIVE_DAYS = 7          # branches with a commit this recent count as active
MAX_BRANCHES = 8

RULES = """\
## How Claude accounts share this repository

Chris works on this repository from several Claude accounts. They share nothing but git,
so STATUS.md is how one session tells the next where things stand.

1. Read STATUS.md below before starting. If another active branch is already doing what
   you've been asked, tell Chris before going on.
2. When you start real work, add a row for your branch under "In progress", with your
   account's label in the Account column, and commit it with your first commit. Push early;
   open a draft pull request when it's worth showing. If a row for the same work names
   another account, that account's session has the context: tell Chris, so he can switch.
3. Before you finish, update STATUS.md on your branch: your row, "Next", "Waiting on
   Chris" and "Recently done". Keep it short: a line per item, and link to the repository's
   own docs for detail. Remove your row when the branch is merged or abandoned.
4. Only Chris reorders "Next" and merges into the default branch, unless he says otherwise.
5. Where this repository's own CLAUDE.md says otherwise (for example, commit on the default
   branch, or only when asked), its rules win.
6. Things that apply to every app go in the Handbook repository (cmarchant/Handbook), not
   here. How this process works, and how to add a project to it: Handbook,
   status-kit/README.md.
7. Every release must meet the Gold Release Standard (Handbook, gold-standard.md): read it
   before a release, and when asked whether this app complies. Some apps hold exemptions
   approved by Chris, listed there: always mention any this app holds in the answer.
"""


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    source = data.get("source", "startup")
    session = data.get("session_id", "unknown")

    def git(*args, timeout=20):
        try:
            r = subprocess.run(["git", *args], cwd=root, capture_output=True,
                               text=True, timeout=timeout)
            return r.returncode, r.stdout.strip()
        except Exception:
            return 1, ""

    if git("rev-parse", "--is-inside-work-tree")[0] != 0:
        return

    out = [RULES, "## This account", "", account_line(root), "", "## Where git stands (checked as this session started)", ""]

    # Fetch every branch. A shallow clone (cloud sessions) stays shallow.
    _, shallow = git("rev-parse", "--is-shallow-repository")
    fetch = ["fetch", "--quiet", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*"]
    if shallow == "true":
        fetch.insert(1, "--depth=1")
    fetched = git(*fetch, timeout=40)[0] == 0
    if not fetched:
        out.append("- Couldn't reach origin, so what follows may be out of date.")

    code, ref = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    default = ref.split("/", 1)[1] if code == 0 and "/" in ref else "main"
    _, branch = git("branch", "--show-current")
    _, dirty = git("status", "--porcelain")
    upstream = f"origin/{default}"
    has_upstream = git("rev-parse", "--verify", "--quiet", upstream)[0] == 0

    if branch == default and has_upstream:
        _, behind = git("rev-list", "--count", f"HEAD..{upstream}")
        if behind not in ("", "0"):
            if dirty:
                out.append(f"- `{default}` is {behind} commit(s) behind {upstream}, and there are "
                           "uncommitted changes, so it wasn't updated. Ask Chris before pulling.")
            elif git("merge", "--ff-only", "--quiet", upstream)[0] == 0:
                out.append(f"- Updated `{default}` to {upstream} ({behind} new commit(s)).")
            else:
                out.append(f"- `{default}` has diverged from {upstream}. Ask Chris before going on.")
        else:
            out.append(f"- On `{default}`, up to date with {upstream}.")
    elif branch:
        line = f"- On branch `{branch}`."
        if has_upstream and shallow != "true":
            _, missing = git("rev-list", "--count", f"HEAD..{upstream}")
            if missing not in ("", "0"):
                line += f" {upstream} has {missing} commit(s) this branch doesn't; merge it if they matter."
        out.append(line)
    if dirty:
        out.append("- The working tree has uncommitted changes.")

    # Other branches with recent commits: probably other sessions' work.
    _, refs = git("for-each-ref", "--sort=-committerdate",
                  "--format=%(refname:short)|%(committerdate:unix)|%(committerdate:short)|%(subject)",
                  "refs/remotes/origin")
    cutoff = time.time() - ACTIVE_DAYS * 86400
    mine = {f"origin/{branch}", upstream, "origin/HEAD", "origin"}
    active = []
    for row in refs.splitlines():
        parts = row.split("|", 3)
        if len(parts) < 4 or parts[0] in mine:
            continue
        try:
            when = int(parts[1])
        except ValueError:
            continue
        if when >= cutoff:
            active.append(f"  - `{parts[0][len('origin/'):]}`: {parts[2]}, \"{parts[3]}\"")
    if active:
        out.append(f"- Other branches with commits in the last {ACTIVE_DAYS} days (other sessions' work?):")
        out.extend(active[:MAX_BRANCHES])
        if len(active) > MAX_BRANCHES:
            out.append(f"  - …and {len(active) - MAX_BRANCHES} more")

    # STATUS.md
    path = os.path.join(root, "STATUS.md")
    out.append("")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if branch and branch != default and has_upstream:
            code, on_main = git("show", f"{upstream}:STATUS.md")
            if code == 0 and on_main.strip() != text.strip():
                out.append(f"Note: STATUS.md on {upstream} differs from this branch's copy "
                           f"(`git diff HEAD {upstream} -- STATUS.md`).")
                out.append("")
        out.append("## STATUS.md")
        out.append("")
        out.append(text.strip())
    else:
        out.append("## STATUS.md")
        out.append("")
        out.append("This repository has no STATUS.md yet. Before you finish, create one from the "
                   "template in Handbook/status-kit/STATUS-template.md.")

    # Remember where the session started, for the Stop hook.
    state_file = os.path.join(tempfile.gettempdir(), f"claude-status-{session}.json")
    if source in ("startup", "clear") or not os.path.exists(state_file):
        _, head = git("rev-parse", "HEAD")
        state = {"head": head, "status": file_hash(path), "tree": tree_hash(dirty),
                 "reminded": ""}
        try:
            with open(state_file, "w") as f:
                json.dump(state, f)
        except OSError:
            pass

    print("\n".join(out))


def tree_hash(porcelain):
    """Hash of `git status --porcelain`, leaving out STATUS.md."""
    lines = [l for l in porcelain.splitlines() if l.split() and l.split()[-1] != "STATUS.md"]
    return hashlib.sha1("\n".join(lines).encode()).hexdigest()


def account_label(root):
    """(label, account id prefix). The label comes from CLAUDE_ACCOUNT, then an `account`
    file in the Claude Code profile folder, then the account id in hooks/accounts.json."""
    label = os.environ.get("CLAUDE_ACCOUNT", "").strip()
    uid = os.environ.get("CLAUDE_CODE_ACCOUNT_UUID", "").strip()[:8].lower()
    if not label:
        folder = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
        try:
            with open(os.path.join(folder, "account")) as f:
                label = f.read().strip()
        except OSError:
            pass
    if not label and uid:
        try:
            with open(os.path.join(root, ".claude", "hooks", "accounts.json")) as f:
                label = json.load(f).get(uid, "")
        except (OSError, ValueError):
            pass
    return label[:20], uid


def account_line(root):
    label, uid = account_label(root)
    if label:
        return (f"This session is Claude account **{label}**. Use `{label}` in STATUS.md's "
                "Account column.")
    hint = f" (its account id starts `{uid}`)" if uid else ""
    return ("This session's Claude account isn't labelled" + hint + ". Before you write the Account "
            "column, ask Chris which account this is, or write `?`. Labelling an account: "
            "Handbook, ACCOUNTS.md, \"Joining a new account\". In a cloud session, once Chris has "
            "given the label, offer to save the Handbook's status-kit/cloud-setup.sh, with that "
            "label on its first line, as this environment's setup script, so every later session "
            "of this account knows it.")


def file_hash(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError:
        return "none"


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never break a session over this
        print(f"(status hook error: {e})")
    sys.exit(0)
