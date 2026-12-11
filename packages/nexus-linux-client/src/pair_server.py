#!/usr/bin/python3 -I
"""A separately authenticated local pkexec action; secret is supplied on stdin.

The upstream UrBackup CLI's set-settings interface temporarily includes a
shared key in its child argv. We never add it to the pkexec argv, log it or
print it, but desktop administrators should be aware of the CLI limitation.
"""
import json
import os
import sys

sys.path.insert(0, '/usr/lib/nexus-linux-client')
from client_pair import PairError, apply_pairing, validate_pair_request
from client_enrollment import enroll_and_pair


MAX_INPUT = 2048


def main(argv: list[str]) -> int:
    if (os.geteuid() != 0 or argv not in (['--pair'], ['--enroll']) or
            not os.environ.get('PKEXEC_UID', '').isdigit() or
            int(os.environ['PKEXEC_UID']) <= 0):
        print(json.dumps({'status': 'blocked', 'reason': 'Local administrator approval required.'}))
        return 2
    try:
        data = sys.stdin.read(MAX_INPUT + 1)
        if len(data) > MAX_INPUT:
            raise PairError('Pairing request exceeds the maximum size.')
        raw = json.loads(data)
        if argv == ['--pair']:
            result = apply_pairing(validate_pair_request(raw))
        else:
            if not isinstance(raw, dict) or set(raw) != {'setup_code'} or not isinstance(raw['setup_code'], str):
                raise PairError('Unexpected setup request fields.')
            result = enroll_and_pair(raw['setup_code'])
    except (ValueError, TypeError, PairError):
        print(json.dumps({'status': 'blocked', 'reason': 'Pairing not confirmed; verify server credentials and local client status.'}))
        return 2
    print(json.dumps(result, separators=(',', ':')))
    return 0 if result.get('status') in ('connection_reported', 'settings_submitted_unverified') else 3


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
