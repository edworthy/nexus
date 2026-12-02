#!/usr/bin/env python3
"""Audit locally built Nexus DEBs without installing them or altering the host."""
import argparse
import hashlib
import io
import json
import pathlib
import subprocess
import sys
import tarfile

ETC_ALLOWED = {
    'nexus-recovery': {'etc/nexus-recovery/config.json', 'etc/nexus-recovery/images.json'},
    'nexus-welcome': {'etc/xdg/autostart/nexus-welcome.desktop'},
    'nexus-headless': {'etc/profile.d/90-nexus-headless.sh'},
    'nexus-core': {'etc/nexus-core/config.json'},
    'nexus-helper': {'etc/nexus-helper/config.json'},
    'nexus-auth': {'etc/nexus-auth/config.json'},
}


def run(*args):
    result = subprocess.run(args, capture_output=True, check=True)
    return result.stdout


def members(data):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
        return {member.name.removeprefix('./'): (member, archive.extractfile(member).read() if member.isfile() else None) for member in archive.getmembers()}


def audit_package(path):
    path = pathlib.Path(path)
    name = run('dpkg-deb', '-f', str(path), 'Package').decode().strip()
    version = run('dpkg-deb', '-f', str(path), 'Version').decode().strip()
    architecture = run('dpkg-deb', '-f', str(path), 'Architecture').decode().strip()
    if name not in ETC_ALLOWED or architecture != 'all' or not version:
        raise ValueError(f'Unsupported Nexus DEB metadata: {path.name}')
    control = members(run('dpkg-deb', '--ctrl-tarfile', str(path)))
    data = members(run('dpkg-deb', '--fsys-tarfile', str(path)))
    etc_files = set()
    for target, (member, _) in data.items():
        segments = pathlib.PurePosixPath(target).parts
        if target.startswith('/') or '..' in segments:
            raise ValueError(f'Unsafe package path: {target}')
        if member.issym() or member.islnk():
            raise ValueError(f'Unexpected symlink in pre-alpha package: {target}')
        if member.ischr() or member.isblk() or member.isfifo():
            raise ValueError(f'Unexpected special file: {target}')
        if member.mode & 0o6000:
            raise ValueError(f'SUID/SGID permission forbidden: {target}')
        if target.startswith('etc/') and member.isfile():
            etc_files.add(target)
    if etc_files != ETC_ALLOWED[name]:
        raise ValueError(f'Unexpected /etc package files: {sorted(etc_files)}')
    lines = control.get('conffiles', (None, b''))[1]
    conffiles = set(lines.decode().splitlines()) if lines else set()
    if conffiles != {'/' + x for x in etc_files}:
        raise ValueError(f'Conffiles do not match /etc payload for {name}: {sorted(conffiles)}')
    if name == 'nexus-core':
        if 'lib/systemd/system/nexus-core.service' not in data:
            raise ValueError('Missing Core systemd service')
        if 'usr/lib/nexus-core/nexus_core.py' not in data:
            raise ValueError('Missing Core Python service')
        for script in ('postinst', 'prerm', 'postrm'):
            if script not in control:
                raise ValueError(f'Missing Core lifecycle script: {script}')
            body = control[script][1].decode()
            if any(v in body for v in ('rm -rf', 'mkfs.', 'wipefs', 'parted ', 'systemctl enable --now')):
                raise ValueError('Unsafe Core lifecycle script')
        post = control['postinst'][1].decode()
        if 'deb-systemd-invoke try-restart' not in post or '[ -d /run/systemd/system ]' not in post:
            raise ValueError('Core upgrades must not start services during image construction')
        settings = json.loads(data['etc/nexus-core/config.json'][1])
        if settings.get('bind_host') != '127.0.0.1' or settings.get('bind_port') != 8767:
            raise ValueError('Core must be local-only by default')
        unit = data['lib/systemd/system/nexus-core.service'][1].decode()
        for token in ('DynamicUser=yes', 'ProtectSystem=strict', 'StateDirectory=nexus-core'):
            if token not in unit:
                raise ValueError('Core service missing minimum security setting: ' + token)
    if name == 'nexus-recovery':
        if 'lib/systemd/system/nexus-recovery.service' not in data:
            raise ValueError('Missing recovery systemd service')
        for script in ('postinst', 'prerm', 'postrm'):
            if script not in control:
                raise ValueError(f'Missing recovery lifecycle script: {script}')
        post = control['postinst'][1].decode()
        if any(s in post for s in ('systemctl enable --now', 'rm -rf', 'mkfs.', 'wipefs', 'parted ')):
            raise ValueError('Unsafe Recovery lifecycle script')
        if 'deb-systemd-invoke try-restart' not in post or '[ -d /run/systemd/system ]' not in post:
            raise ValueError('Recovery upgrades must not start services inside build chroots')
        settings = json.loads(data['etc/nexus-recovery/config.json'][1])
        if settings.get('admin_host') != '127.0.0.1' or settings.get('boot_host') != '127.0.0.1':
            raise ValueError('Recovery listeners must remain loopback-only by default')
    if name == 'nexus-auth':
        required_files = ('lib/systemd/system/nexus-auth.service',
                          'usr/lib/nexus-auth/nexus_auth.py', 'usr/bin/nexus-auth-setup')
        if any(p not in data for p in required_files):
            raise ValueError('Missing B006 HTTPS authentication files')
        config = json.loads(data['etc/nexus-auth/config.json'][1])
        if config != {'bind_host': '127.0.0.1', 'bind_port': 8768}:
            raise ValueError('B006 authentication must be loopback-only')
        unit = data['lib/systemd/system/nexus-auth.service'][1].decode()
        for requirement in ('DynamicUser=yes', 'StateDirectory=nexus-auth',
                            'StateDirectoryMode=0700', 'ProtectSystem=strict',
                            'NoNewPrivileges=yes', 'UMask=0077'):
            if requirement not in unit:
                raise ValueError('Missing B006 security boundary: ' + requirement)
        for member_path in data:
            if member_path.startswith('var/lib/nexus-auth') or member_path.endswith(('bootstrap.token', 'https.key', 'auth.sqlite3')):
                raise ValueError('Secrets must not ship inside Nexus Auth package')
        for script in ('postinst', 'prerm', 'postrm'):
            if script not in control:
                raise ValueError('Missing B006 maintainer script ' + script)
            body = control[script][1].decode()
            if any(term in body for term in ('deb-systemd-invoke start', 'deb-systemd-helper enable',
                                            'systemctl enable --now', 'mkfs.', 'wipefs', 'parted ', 'rm -rf')):
                raise ValueError('B006 must not autostart or mutate disks on package install')
        if 'deb-systemd-invoke try-restart' not in control['postinst'][1].decode():
            raise ValueError('B006 upgrade may only try-restart an existing service')
    if name == 'nexus-helper':
        if 'lib/systemd/system/nexus-helper.service' not in data:
            raise ValueError('Missing helper systemd unit')
        unit = data['lib/systemd/system/nexus-helper.service'][1].decode()
        for required in ('User=root', 'RuntimeDirectoryMode=0700', 'LogsDirectoryMode=0700',
                         'RestrictAddressFamilies=AF_UNIX', 'ProtectSystem=strict',
                         'CapabilityBoundingSet=', 'UMask=0077'):
            if required not in unit:
                raise ValueError('Missing helper hardening: ' + required)
        for script in ('postinst', 'prerm', 'postrm'):
            if script not in control:
                raise ValueError('Missing helper lifecycle script ' + script)
        post = control['postinst'][1].decode()
        if any(bad in post for bad in ('deb-systemd-invoke start', 'systemctl enable --now',
                                      'mkfs.', 'wipefs', 'parted ', 'rm -rf')):
            raise ValueError('Helper auto-start or dangerous installer action forbidden')
        config = json.loads(data['etc/nexus-helper/config.json'][1])
        if config != {'socket_path': '/run/nexus-helper/control.sock',
                      'audit_path': '/var/log/nexus-helper/audit.jsonl'}:
            raise ValueError('Helper path or action policy changed')
        if 'usr/bin/nexus-helperctl' not in data:
            raise ValueError('Missing operator CLI')
    return {
        'package': name, 'version': version, 'architecture': architecture,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'declared_conffiles': sorted(conffiles), 'file_count': len(data),
        'service_enabled': None, 'installed_on_host': False,
    }


def main():
    ap = argparse.ArgumentParser(description='Read-only Nexus DEB package policy auditor')
    ap.add_argument('debs', nargs='+', type=pathlib.Path)
    ap.add_argument('--output', type=pathlib.Path)
    args = ap.parse_args()
    try:
        result = {'status': 'pass', 'mode': 'archive_only_no_host_mutation', 'packages': [audit_package(p) for p in args.debs]}
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f'PACKAGE AUDIT FAILED: {exc}', file=sys.stderr)
        return 2
    output = json.dumps(result, indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.write_text(output)
    else:
        print(output, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
