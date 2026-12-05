#!/usr/bin/env python3
"""Root-authorised owner enrolment, with a browser or legacy terminal flow."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPSHandler, ProxyHandler

STATE = Path('/var/lib/nexus-auth')
CONFIG = Path('/etc/nexus-auth/config.json')


def endpoint():
    cfg = json.loads(CONFIG.read_text(encoding='utf-8'))
    port = cfg['bind_port']
    if cfg['bind_host'] != '127.0.0.1' or type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('Invalid loopback HTTPS configuration')
    return port


def ready(port):
    """Wait for the freshly started service, pinning its local certificate."""
    for _ in range(30):
        try:
            state = STATE.resolve(strict=True)
            cert = state / 'https.crt'
            ctx = ssl.create_default_context(cafile=str(cert))
            opener = build_opener(ProxyHandler({}), HTTPSHandler(context=ctx))
            with opener.open(f'https://127.0.0.1:{port}/api/v1/auth/status', timeout=2) as response:
                status = json.load(response)
            if (type(status.get('setup_required')) is not bool or
                    status.get('https') is not True or status.get('remote_access') is not False):
                raise ValueError('Unexpected authentication status')
            return state, cert, opener, status
        except (OSError, URLError):
            time.sleep(1)
    raise ValueError('Nexus HTTPS did not become ready; check systemctl status nexus-auth')


def read_code(state):
    record = json.loads((state / 'bootstrap.token').read_text(encoding='ascii'))
    code = record['token']
    if not isinstance(code, str) or not code or type(record['expires']) is not int:
        raise ValueError('Invalid bootstrap record')
    return code if record['expires'] > time.time() + 30 else None


def access_details(port, cert):
    der = ssl.PEM_cert_to_DER_cert(cert.read_text(encoding='ascii'))
    fingerprint = ':'.join(f'{b:02X}' for b in hashlib.sha256(der).digest())
    print(f'Browser: https://127.0.0.1:{port}/console/')
    print('Headless access from another computer (existing trusted SSH account required):')
    print(f'  ssh -N -L 127.0.0.1:{port}:127.0.0.1:{port} user@server')
    print('Verify the browser certificate SHA-256 fingerprint before entering credentials:')
    print(fingerprint)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', action='store_true', help='show a short-lived browser setup code')
    args = parser.parse_args(argv)
    if os.geteuid() != 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        print('Run using sudo in an interactive, trusted server terminal.', file=sys.stderr)
        return 1
    try:
        port = endpoint()
        state, cert, opener, status = ready(port)
        if not status['setup_required']:
            access_details(port, cert)
            print('Owner already configured. Sign in; no account or token changed.')
            return 0
        code = read_code(state)
        if code is None:
            # Refresh an expired, unclaimed bootstrap through its existing creator.
            subprocess.run(['/usr/bin/systemctl', 'restart', 'nexus-auth.service'],
                           check=True, timeout=40)
            state, cert, opener, status = ready(port)
            if not status['setup_required']:
                access_details(port, cert)
                return 0
            code = read_code(state)
        if code is None:
            raise ValueError('Setup code expired; retry setup')
        if args.browser:
            access_details(port, cert)
            print('One-time setup code (private; expires within 15 minutes):')
            print(code)
            print('Enter this code in the verified Nexus browser wizard. Never share it.')
            return 0
        username = input('Choose owner username (3-32 ASCII characters): ').strip()
        pwd = getpass.getpass('New owner password (14+ characters): ')
        confirm = getpass.getpass('Repeat new password: ')
        if pwd != confirm:
            raise ValueError('Passwords did not match')
        payload = json.dumps({'username': username, 'password': pwd, 'bootstrap': code}).encode('utf-8')
        req = Request(f'https://127.0.0.1:{port}/api/v1/auth/enroll', data=payload,
                      headers={'Content-Type': 'application/json'}, method='POST')
        with opener.open(req, timeout=5) as response:
            if response.status != 201:
                raise ValueError('Owner enrollment was refused')
        access_details(port, cert)
        print('Owner created. Sign in to the Nexus console.')
        return 0
    except (OSError, HTTPError, URLError, ValueError, KeyError, TypeError,
            ssl.SSLError, subprocess.SubprocessError):
        # Do not include exception details that could contain secret material.
        print('Setup did not complete. Check Nexus Auth service, TLS and setup status.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
