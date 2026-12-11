#!/usr/bin/python3 -I
"""Fixed PolicyKit operations for trusting a Nexus update source or updating."""
import json
import os
import sys

sys.path.insert(0, "/usr/lib/nexus-linux-client")
from client_update import (ClientUpdateError, install_latest_update,
                           release_metadata, save_update_source,
                           validate_update_source)

MAX_INPUT = 2048


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate request field")
        result[key] = value
    return result


def main(argv: list[str]) -> int:
    if (os.geteuid() != 0 or argv not in (["--trust"], ["--install"]) or
            not os.environ.get("PKEXEC_UID", "").isdigit() or
            int(os.environ["PKEXEC_UID"]) <= 0):
        print(json.dumps({"status": "blocked", "reason": "Local administrator approval required."}))
        return 2
    try:
        if argv == ["--trust"]:
            text = sys.stdin.read(MAX_INPUT + 1)
            if len(text) > MAX_INPUT:
                raise ClientUpdateError("Update source request is too large.")
            payload = json.loads(text, object_pairs_hook=unique_object)
            if (not isinstance(payload, dict) or
                    set(payload) != {"server_url", "tls_fingerprint"}):
                raise ClientUpdateError("Unexpected update source fields.")
            source = validate_update_source(payload["server_url"], payload["tls_fingerprint"])
            # Verify the exact pin and the checksum endpoint before storing it.
            release_metadata(source)
            save_update_source(source["server_url"], source["tls_fingerprint"])
            result = {"status": "source_trusted"}
        else:
            result = install_latest_update()
    except (ClientUpdateError, OSError, ValueError, TypeError, json.JSONDecodeError):
        print(json.dumps({"status": "failed", "reason": "Update refused or could not be verified."}))
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result.get("status") in ("source_trusted", "updated", "up_to_date") else 3


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
