#!/usr/bin/env python3
"""Project Nexus recovery HTTP bootstrap. Pre-alpha: no disk or DHCP writes."""
import argparse
import hashlib
import ipaddress
import json
import logging
import os
import re
import signal
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

VERSION = '0.1.0-alpha.1'
MAX_MENU_BYTES = 65536
VALID_ID = re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,31}$')
VALID_FILE = re.compile(r'^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,95}\.ipxe$')
VALID_SHA = re.compile(r'^[0-9a-f]{64}$')
DEFAULT_CONFIG = {
    'admin_host': '127.0.0.1', 'admin_port': 8765,
    'boot_host': '127.0.0.1', 'boot_port': 8766,
    'advertise_host': '127.0.0.1',
    'image_dir': '/var/lib/nexus-recovery/images',
    'manifest': '/etc/nexus-recovery/images.json',
    'web_file': '/usr/share/nexus-recovery/index.html',
}
LOG = logging.getLogger('nexus-recovery')


def load_config(path):
    cfg = DEFAULT_CONFIG.copy()
    if path:
        with open(path, encoding='utf-8') as fh:
            source = json.load(fh)
        if not isinstance(source, dict) or set(source) - set(DEFAULT_CONFIG):
            raise ValueError('Unknown or invalid configuration keys')
        cfg.update(source)
    if cfg['admin_host'] != '127.0.0.1':
        raise ValueError('Admin UI is local-only until authentication and TLS are implemented')
    for port in ('admin_port', 'boot_port'):
        if type(cfg[port]) is not int or not 1024 <= cfg[port] <= 65535:
            raise ValueError('Port must be an unprivileged integer 1024-65535')
    if cfg['admin_port'] == cfg['boot_port'] and cfg['admin_host'] == cfg['boot_host']:
        raise ValueError('Admin and boot listeners must use different sockets')
    # An IPv4 address is required for this early release: avoid injecting arbitrary
    # hostnames / iPXE commands into unauthenticated boot menus.
    ipaddress.IPv4Address(cfg['advertise_host'])
    ipaddress.IPv4Address(cfg['boot_host'])
    for name in ('image_dir', 'manifest', 'web_file'):
        if not isinstance(cfg[name], str) or not Path(cfg[name]).is_absolute():
            raise ValueError(name + ' must be an absolute path')
    return cfg


def read_images(cfg):
    """Only display manually approved, hash-verified, locally hosted iPXE scripts."""
    image_root = Path(cfg['image_dir']).resolve()
    manifest = Path(cfg['manifest'])
    if not manifest.is_file():
        return []
    try:
        entries = json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        LOG.warning('Cannot read image manifest: %s', exc)
        return []
    if not isinstance(entries, list):
        return []
    output = []
    used = set()
    for item in entries[:100]:
        if not isinstance(item, dict) or item.get('approved') is not True:
            continue
        ident, name, digest = item.get('id'), item.get('file'), item.get('sha256')
        if not all(isinstance(v, str) for v in (ident, name, digest)):
            continue
        if not VALID_ID.fullmatch(ident) or not VALID_FILE.fullmatch(name) or not VALID_SHA.fullmatch(digest):
            continue
        if ident in used or name in used:
            continue
        path = (image_root / name).resolve()
        if not path.is_relative_to(image_root) or not path.is_file() or not path.stat().st_size <= MAX_MENU_BYTES:
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if not data.startswith(b'#!ipxe\n') or hashlib.sha256(data).hexdigest() != digest:
            continue
        label = item.get('label', ident)
        if not isinstance(label, str) or not 1 <= len(label) <= 60 or any(ord(ch) < 32 or ord(ch) > 126 for ch in label):
            continue
        used.update((ident, name))
        output.append({'id': ident, 'file': name, 'label': label})
    return output


def ipxe_menu(cfg):
    images = read_images(cfg)
    boot_url = 'http://%s:%s' % (cfg['advertise_host'], cfg['boot_port'])
    lines = [
        '#!ipxe', '# Project Nexus recovery menu -- no automatic disk writes',
        'set nexus_base ' + boot_url, ':nexus_menu',
        'menu Project Nexus - Network Recovery (alpha)',
        'item --gap -- Locally approved recovery images:',
    ]
    for item in images:
        lines.append('item run_' + item['id'] + ' ' + item['label'])
    if not images:
        lines.append('item none No approved recovery images published')
    lines += [
        'item --gap -- Tools:', 'item info Show network interfaces',
        'item exit Exit to firmware / previous menu',
        'choose --default exit --timeout 20000 selection || goto exit',
        'goto ${selection} || goto error', ':none',
        'echo No verified rescue image is currently available.',
        'sleep 3', 'goto nexus_menu', ':info', 'ifstat', 'sleep 5',
        'goto nexus_menu',
    ]
    for item in images:
        lines += [':run_' + item['id'],
                  'echo Loading locally approved rescue script: ' + item['label'],
                  'chain ${nexus_base}/images/' + item['file'] + ' || goto error',
                  'goto nexus_menu']
    lines += [':error', 'echo Unable to load the selected image.', 'sleep 5',
              'goto nexus_menu', ':exit', 'exit', '']
    return '\n'.join(lines).encode('utf-8')


def host_metrics():
    uptime = None
    mem_total = mem_available = None
    try:
        uptime = round(float(Path('/proc/uptime').read_text().split()[0]))
        memory = {}
        for line in Path('/proc/meminfo').read_text().splitlines():
            name, _, rest = line.partition(':')
            if name in ('MemTotal', 'MemAvailable'):
                memory[name] = int(rest.strip().split()[0]) * 1024
        mem_total, mem_available = memory.get('MemTotal'), memory.get('MemAvailable')
    except (OSError, ValueError, IndexError):
        pass
    interfaces = []
    for nic in sorted(Path('/sys/class/net').glob('*')):
        if nic.name == 'lo' or not re.fullmatch(r'[A-Za-z0-9_.:-]+', nic.name):
            continue
        try:
            rx = int((nic / 'statistics/rx_bytes').read_text())
            tx = int((nic / 'statistics/tx_bytes').read_text())
            state = (nic / 'operstate').read_text().strip()
            interfaces.append({'name': nic.name, 'state': state,
                               'rx_bytes': rx, 'tx_bytes': tx})
        except (OSError, ValueError):
            continue
    return {'hostname': socket.gethostname(), 'uptime_seconds': uptime,
            'memory_total_bytes': mem_total, 'memory_available_bytes': mem_available,
            'interfaces': interfaces}


def make_handler(cfg, *, admin):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'NexusRecovery/' + VERSION
        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ('/healthz', '/readyz'):
                return self.respond(200, b'OK\n', 'text/plain; charset=utf-8')
            if admin:
                if path == '/api/v1/status':
                    images = read_images(cfg)
                    payload = {'version': VERSION, 'mode': 'pre-alpha',
                               'boot_http_bind': cfg['boot_host'] + ':' + str(cfg['boot_port']),
                               'boot_url': 'http://%s:%d/boot.ipxe' % (cfg['advertise_host'], cfg['boot_port']),
                               'pxe_tftp': 'not installed', 'dhcp': 'not configured',
                               'images_approved': len(images), 'images': images,
                               'recovery_tested': False, 'host': host_metrics()}
                    return self.respond(200, json.dumps(payload).encode('utf-8'), 'application/json')
                if path in ('/', '/index.html'):
                    try:
                        page = Path(cfg['web_file']).read_bytes()
                    except OSError:
                        return self.respond(503, b'Web asset unavailable\n', 'text/plain')
                    return self.respond(200, page, 'text/html; charset=utf-8')
                return self.respond(404, b'Not found\n', 'text/plain')
            if path == '/boot.ipxe':
                return self.respond(200, ipxe_menu(cfg), 'text/plain; charset=utf-8')
            if path.startswith('/images/'):
                filename = path.removeprefix('/images/')
                item = next((i for i in read_images(cfg) if i['file'] == filename), None)
                if item:
                    image = (Path(cfg['image_dir']).resolve() / filename).read_bytes()
                    return self.respond(200, image, 'text/plain; charset=utf-8')
            return self.respond(404, b'Not found\n', 'text/plain')

        def do_POST(self):
            return self.respond(405, b'Read-only alpha\n', 'text/plain')

        def respond(self, status, body, mime):
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            LOG.info('%s %s', self.address_string(), fmt % args)
    return Handler


def create_servers(cfg):
    admin = ThreadingHTTPServer((cfg['admin_host'], cfg['admin_port']), make_handler(cfg, admin=True))
    try:
        boot = ThreadingHTTPServer((cfg['boot_host'], cfg['boot_port']), make_handler(cfg, admin=False))
    except Exception:
        admin.server_close()
        raise
    for server in (admin, boot):
        server.daemon_threads = True
    return admin, boot


def main(argv=None):
    parser = argparse.ArgumentParser(description='Project Nexus recovery bootstrap service')
    parser.add_argument('--config', default=None, help='Absolute path to JSON config')
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    admin, boot = create_servers(cfg)
    LOG.info('Nexus admin bound to http://127.0.0.1:%d (local only)', cfg['admin_port'])
    LOG.info('iPXE boot endpoint http://%s:%d/boot.ipxe', cfg['boot_host'], cfg['boot_port'])
    threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (admin, boot)]
    for t in threads:
        t.start()
    shutdown = threading.Event()
    def stop(_signum, _frame):
        shutdown.set()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        shutdown.wait()
    finally:
        for server in (admin, boot):
            server.shutdown()
            server.server_close()
        for t in threads:
            t.join(timeout=2)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        LOG.error('Cannot start Nexus recovery: %s', exc)
        sys.exit(1)
