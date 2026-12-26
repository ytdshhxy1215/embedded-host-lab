"""Append one project event or validate Git's staged/committed audit trail."""
from datetime import datetime
from pathlib import Path
import subprocess
import sys

LOG = "AUDIT.md"


def git(*args):
    return subprocess.check_output(["git", *args])


def check(old, new, label):
    if not new.startswith(old) or not new[len(old):].strip():
        raise SystemExit(f"{label}: AUDIT.md must grow by appending only")
    if not new.endswith(b"\n"):
        raise SystemExit(f"{label}: missing final newline")
    new.decode("utf-8")


def main(args):
    if args == ["staged"]:
        check(git("show", "HEAD:" + LOG), git("show", ":" + LOG), "index")
    elif args == ["history"]:
        commits = git("rev-list", "--reverse", "--first-parent", "HEAD").decode().split()
        old = b""
        for commit in commits:
            current = git("show", commit + ":" + LOG)
            check(old, current, commit)
            old = current
        print(f"OK: {len(commits)} commits")
    elif len(args) == 3 and args[0] == "append":
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with Path(LOG).open("a", encoding="utf-8", newline="\n") as log:
            log.write(f"\n## {stamp} · {args[1]}\n\n{args[2]}\n")
    else:
        raise SystemExit('Usage: python tools/audit.py staged | history | append "title" "details"')


if __name__ == "__main__":
    main(sys.argv[1:])
