#!/usr/bin/python3
"""Manual root-only Nexus Secure Operations client. No web API or shell."""
import argparse
import json
import socket
import sys

SOCKET = '/run/nexus-helper/control.sock'


def request(socket_path, payload):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(25)
        sock.connect(socket_path)
        sock.sendall(json.dumps(payload, separators=(',', ':')).encode('utf-8') + b'\n')
        with sock.makefile('rb') as reply:
            raw = reply.readline(8192)
        if not raw or not raw.endswith(b'\n'):
            raise OSError('invalid helper reply')
        return json.loads(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Nexus root-only service-control helper')
    parser.add_argument('command', choices=['status', 'audit-verify', 'restart-recovery'])
    args = parser.parse_args(argv)
    try:
        if args.command in ('status', 'audit-verify'):
            value = request(SOCKET, {'v': 1, 'op': 'status' if args.command == 'status' else 'audit_verify'})
        else:
            plan = request(SOCKET, {'v': 1, 'op': 'plan', 'action': 'service_try_restart',
                                    'target': 'nexus-recovery.service'})
            if not plan.get('ok'):
                raise OSError('helper refused plan: ' + plan.get('error', 'unknown'))
            print('Dry run:', plan['impact'])
            print('Enter the exact phrase to approve, or Ctrl+C to cancel:')
            print(' ', plan['consent_required'])
            # Only operator entering the exact phrase can approve this plan.
            answer = input('Consent phrase: ')
            if answer != plan['consent_required']:
                print('No action performed: consent did not match.', file=sys.stderr)
                return 2
            value = request(SOCKET, {'v': 1, 'op': 'apply', 'plan_id': plan['plan_id'],
                                     'token': plan['token'], 'consent': answer})
        print(json.dumps(value, indent=2, sort_keys=True))
        return 0 if value.get('ok') else 1
    except (OSError, ValueError, KeyError, KeyboardInterrupt, EOFError) as exc:
        print('Nexus helper client: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
