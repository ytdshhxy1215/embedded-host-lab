"""Append one project event or validate Git's staged/committed audit trail."""
from datetime import datetime
from pathlib import Path
import subprocess
import sys

LOG = "AUDIT.md"


def append_event(data):
    if sys.platform != "win32":
        with Path(LOG).open("ab") as log:
            log.write(data)
        return

    # The Windows CRT requests overwrite rights even for open("ab").
    # Ask for FILE_APPEND_DATA only. Never open for truncation.
    import ctypes
    from ctypes import wintypes as w
    import msvcrt
    import os

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    create.restype = w.HANDLE
    handle = create(LOG, 0x0004, 1, None, 3, 0, None)
    if handle == w.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
    except Exception:
        kernel.CloseHandle(w.HANDLE(handle))
        raise
    try:
        if os.write(fd, data) != len(data):
            raise OSError("short audit write")
    finally:
        os.close(fd)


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
        append_event(f"\n## {stamp} · {args[1]}\n\n{args[2]}\n".encode("utf-8"))
    else:
        raise SystemExit('Usage: python tools/audit.py staged | history | append "title" "details"')


if __name__ == "__main__":
    main(sys.argv[1:])
