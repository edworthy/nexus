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
    'nexus-web': set(),
}


def run(*args):
    result = subprocess.run(args, capture_output=True, check=True)
    return result.stdout


def debian_version_at_least(actual: str, minimum: str) -> bool:
    """Use dpkg's Debian ordering (0.1.0-10 > 0.1.0-9), not lexical strings."""
    proc = subprocess.run(
        ['dpkg', '--compare-versions', actual, 'ge', minimum], check=False
    )
    if proc.returncode not in (0, 1):
        raise ValueError('Invalid Debian package version for audit')
    return proc.returncode == 0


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
    expected_etc = ETC_ALLOWED[name].copy()
    if name == 'nexus-welcome' and version == '0.1.0-3':
        expected_etc.add('etc/firefox/policies/policies.json')
        browser = json.loads(data['etc/firefox/policies/policies.json'][1])
        homepage = browser.get('policies', {}).get('Homepage', {})
        if (homepage.get('URL') != 'https://127.0.0.1:8768/console/' or
            homepage.get('StartPage') != 'homepage' or
            homepage.get('Locked') is not False):
            raise ValueError('GNOME development Firefox policy is not the local Nexus Console homepage')
        dependencies = run('dpkg-deb', '-f', str(path), 'Depends').decode()
        if 'firefox-esr' not in dependencies:
            raise ValueError('Development Welcome must depend on Firefox ESR')
        if 'usr/share/applications/nexus-console.desktop' not in data:
            raise ValueError('Missing Nexus Console Firefox shortcut')
    if etc_files != expected_etc:
        raise ValueError(f'Unexpected /etc package files: {sorted(etc_files)}')
    lines = control.get('conffiles', (None, b''))[1]
    conffiles = set(lines.decode().splitlines()) if lines else set()
    if conffiles != {'/' + x for x in etc_files}:
        raise ValueError(f'Conffiles do not match /etc payload for {name}: {sorted(conffiles)}')
    if name == 'nexus-core':
        if debian_version_at_least(version, '0.1.0-17'):
            for module in ('nexus_runtime.py', 'nexus_service_state.py'):
                if 'usr/lib/nexus-core/' + module not in data:
                    raise ValueError('Missing Core runtime/service observer')
            runtime_unit = data['lib/systemd/system/nexus-core.service'][1].decode()
            if not all(token in runtime_unit for token in ('Type=notify', 'NotifyAccess=main', 'RestartPreventExitStatus=78', 'StartLimitBurst=3', 'StateDirectoryMode=0700')):
                raise ValueError('Core readiness or restart protection missing')
        if debian_version_at_least(version, '0.1.0-16') and 'usr/lib/nexus-core/nexus_host_hardware.py' not in data:
            raise ValueError('Missing host graphics/identity reader')
        if 'lib/systemd/system/nexus-core.service' not in data:
            raise ValueError('Missing Core systemd service')
        if 'usr/lib/nexus-core/nexus_core.py' not in data:
            raise ValueError('Missing Core Python service')
        if 'usr/lib/nexus-core/nexus_network.py' not in data:
            raise ValueError('Missing B009 host-network sampler')
        if debian_version_at_least(version, '0.1.0-13'):
            expected = (
                'usr/lib/nexus-core/nexus_smb_runtime.py',
                'usr/lib/nexus-core/nexus_smb_identity.py',
                'usr/lib/nexus-core/nexus_smb_access.py',
                'usr/lib/nexus-core/nexus_smb_repository.py',
                'usr/lib/nexus-core/nexus_smb_status.py',
                'lib/systemd/system/nexus-smb-guard.service',
                'lib/systemd/system/nexus-smb-guard.timer',
                'usr/bin/nexus-smbctl', 'usr/bin/nexus-smbaccess',
                'usr/bin/nexus-smbrepo', 'lib/systemd/system/nexus-smb.service',
            )
            if any(item not in data for item in expected):
                raise ValueError('Missing B011 private Samba runtime or recovery controls')
            unit = data['lib/systemd/system/nexus-smb.service'][1].decode()
            if ('ExecStartPre=/usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_runtime.py verify-installed' not in unit
                    or 'ProtectSystem=strict' not in unit
                    or 'ExecStart=/usr/sbin/smbd --foreground' not in unit):
                raise ValueError('Unexpected B011 Samba service safety boundary')
        if debian_version_at_least(version, '0.1.0-9') and (
                'usr/bin/nexus-smb-stage' not in data or
                'usr/lib/nexus-core/nexus_smb_stage.py' not in data):
            raise ValueError('Missing B011 offline root-owned SMB preview staging')
        if debian_version_at_least(version, '0.1.0-8') and (
                'usr/bin/nexus-smb-plan' not in data or
                'usr/lib/nexus-core/nexus_smb_plan.py' not in data):
            raise ValueError('Missing B011 safe, read-only SMB share plan')
        if debian_version_at_least(version, '0.1.0-6') and 'usr/bin/nexus-backup-targets' not in data:
            raise ValueError('Missing B011 local read-only backup target CLI')
        if debian_version_at_least(version, '0.1.0-5') and 'usr/lib/nexus-core/nexus_backup_targets.py' not in data:
            raise ValueError('Missing B011 read-only backup target preflight')
        if 'usr/lib/nexus-core/nexus_telemetry.py' not in data:
            raise ValueError('Missing read-only Core telemetry module')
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
        if debian_version_at_least(version, '0.1.0-22'):
            post = control['postinst'][1].decode()
            if ('SupplementaryGroups=nexus-smb-status' not in unit or
                    'ReadOnlyPaths=/etc/nexus-core /var/lib/nexus-smb-stage' not in unit or
                    'addgroup --system --quiet nexus-smb-status' not in post or
                    'nexus_smb_stage.py status-access' not in post):
                raise ValueError('Core staged-preview filename observation is not safely configured')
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
        if debian_version_at_least(version, '0.1.0-15') and 'usr/lib/nexus-auth/nexus_build_info.py' not in data:
            raise ValueError('Missing installed package observer')
        required = ('lib/systemd/system/nexus-auth.service', 'usr/lib/nexus-auth/nexus_auth.py',
                    'usr/bin/nexus-auth-setup', 'usr/lib/nexus-auth/nexus_lan.py')
        if any(path not in data for path in required):
            raise ValueError('Missing Auth service files')
        config = json.loads(data['etc/nexus-auth/config.json'][1])
        if config != {'bind_host': '127.0.0.1', 'bind_port': 8768}:
            raise ValueError('Auth must bind to loopback HTTPS')
        unit = data['lib/systemd/system/nexus-auth.service'][1].decode()
        for required_setting in ('DynamicUser=yes', 'StateDirectory=nexus-auth',
                                 'StateDirectoryMode=0700', 'ProtectSystem=strict',
                                 'NoNewPrivileges=yes', 'UMask=0077'):
            if required_setting not in unit:
                raise ValueError('Auth systemd hardening missing: ' + required_setting)
        for member_path in data:
            if member_path.startswith('var/lib/nexus-auth') or member_path.endswith(('bootstrap.token','https.key','auth.sqlite3')):
                raise ValueError('Secrets must not ship in package')
        for script in ('postinst', 'prerm', 'postrm'):
            if script not in control:
                raise ValueError('Auth maintainer script missing: ' + script)
            body = control[script][1].decode()
            if any(x in body for x in ('deb-systemd-invoke start', 'deb-systemd-helper enable',
                                      'systemctl enable --now', 'mkfs.', 'wipefs', 'parted ', 'rm -rf')):
                raise ValueError('Auth must not auto-start or modify disks')
        if 'deb-systemd-invoke try-restart' not in control['postinst'][1].decode():
            raise ValueError('Auth upgrade may only try-restart')
    if name == 'nexus-web':
        if control.get('postinst') or control.get('prerm') or control.get('postrm'):
            raise ValueError('Web assets must not carry maintainer hooks')
        if 'usr/share/nexus-web/index.html' not in data:
            raise ValueError('Compiled Web index missing')
        html = data['usr/share/nexus-web/index.html'][1].decode('utf-8')
        if '/console/assets/' not in html or '<script>' in html or '/src/' in html:
            raise ValueError('Web bundle must use CSP-compatible local modules')
        setup_html = 'usr/share/nexus-web/components-setup.html'
        if setup_html not in data:
            raise ValueError('Component setup page missing')
        setup = data[setup_html][1].decode('utf-8')
        if '/console/assets/nexus-components-setup.js' not in setup or '<script>' in setup or '/src/' in setup or 'http://' in setup or 'https://' in setup:
            raise ValueError('Component setup page must use CSP-compatible local modules')
        static_files = [p for p, (member, _) in data.items() if p.startswith('usr/share/nexus-web/') and member.isfile() and p not in {'usr/share/nexus-web/index.html', setup_html}]
        if not static_files or not any(p.endswith('.js') for p in static_files) or not any(p.endswith('.css') for p in static_files):
            raise ValueError('Web bundle JS or CSS missing')
        import re
        if any(not re.fullmatch(r'usr/share/nexus-web/assets/[A-Za-z0-9_-]+\.(js|css)', p) for p in static_files):
            raise ValueError('Web bundle has unapproved asset')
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
