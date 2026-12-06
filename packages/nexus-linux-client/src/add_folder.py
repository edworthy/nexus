#!/usr/bin/python3 -I
"""pkexec-only, bounded local UrBackup folder enrollment; no GUI/root shell."""
import json
import os
from pathlib import Path
import pwd
import sys

sys.path.insert(0, "/usr/lib/nexus-linux-client")
from client_core import ClientError, register_folder


def main(argv: list[str]) -> int:
    if (os.geteuid() != 0 or len(argv) != 2 or argv[0] != "--path"
            or not os.environ.get("PKEXEC_UID", "").isdigit()):
        print(json.dumps({"status": "blocked", "reason": "Authorisation required."}))
        return 2
    uid = int(os.environ["PKEXEC_UID"])
    if uid <= 0:
        print(json.dumps({"status": "blocked", "reason": "Invalid local user."}))
        return 2
    try:
        home = Path(pwd.getpwuid(uid).pw_dir)
        result = register_folder(argv[1], home)
    except (KeyError, ClientError) as exc:
        detail = str(exc) if isinstance(exc, ClientError) else "Unknown local user."
        print(json.dumps({"status": "blocked", "reason": detail}))
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
