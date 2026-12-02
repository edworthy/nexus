#!/usr/bin/env python3
"""B006 root-only first-owner setup via certificate-verified loopback HTTPS."""
import getpass
import json
import os
from pathlib import Path
import ssl
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

STATE = Path('/var/lib/nexus-auth')
CONFIG = Path('/etc/nexus-auth/config.json')


def main():
    if os.geteuid() != 0:
        print('Run using sudo on the Nexus server console.', file=sys.stderr)
        return 1
    try:
        state = STATE.resolve(strict=True)
        bootstrap = json.loads((state / 'bootstrap.token').read_text(encoding='ascii'))['token']
        port = json.loads(CONFIG.read_text(encoding='utf-8'))['bind_port']
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError('Invalid local HTTPS port')
        cert = state / 'https.crt'
        ctx = ssl.create_default_context(cafile=str(cert))
        username = input('Choose owner username (3-32 ASCII characters): ').strip()
        pwd = getpass.getpass('New owner password (14+ characters): ')
        confirm = getpass.getpass('Repeat new password: ')
        if pwd != confirm:
            raise ValueError('Passwords did not match')
        payload = json.dumps({'username': username, 'password': pwd, 'bootstrap': bootstrap}).encode('utf-8')
        req = Request(f'https://127.0.0.1:{port}/api/v1/auth/enroll', data=payload,
                      headers={'Content-Type': 'application/json'}, method='POST')
        with urlopen(req, context=ctx, timeout=5) as response:
            if response.status != 201:
                raise ValueError('Owner enrollment was refused')
        print('Owner created. Open https://localhost:%d via the server console or an SSH tunnel to log in.' % port)
        return 0
    except (OSError, HTTPError, URLError, ValueError, KeyError, ssl.SSLError) as exc:
        print('Setup did not complete: %s' % exc, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
