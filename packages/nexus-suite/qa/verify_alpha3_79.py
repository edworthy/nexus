#!/usr/bin/env python3
"""Read-only, manifest-driven maintenance/embedded-client release gate.

The historical filename remains a compatible entry point for older build docs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
MODULES = {'nexus-auth': 'NEXUS_AUTH_VERSION', 'nexus-core': 'NEXUS_CORE_VERSION',
           'nexus-helper': 'NEXUS_HELPER_VERSION', 'nexus-recovery': 'NEXUS_RECOVERY_VERSION',
           'nexus-web': 'NEXUS_WEB_VERSION', 'nexus-welcome': 'NEXUS_WELCOME_DEV_VERSION'}
FILES = {'usr/bin/nexus-maintenance': 'packages/nexus-suite/assets/nexus-maintenance',
         'usr/bin/nexus-urbackup-install': 'packages/nexus-suite/assets/nexus-urbackup-install',
         'usr/lib/nexus-suite/nexus_setup_broker.py': 'packages/nexus-suite/assets/nexus_setup_broker.py',
         'usr/lib/nexus-auth/nexus_auth.py': 'services/nexus-auth/src/nexus_auth.py',
         'usr/lib/nexus-auth/nexus_lan.py': 'services/nexus-auth/src/nexus_lan.py',
         'usr/share/nexus-web/components-setup.html': 'web/nexus-web/public/components-setup.html',
         **{'usr/share/nexus-web/assets/nexus-components-' + suffix:
            'web/nexus-web/public/assets/nexus-components-' + suffix
            for suffix in ('setup.js', 'setup.css', 'launcher.js', 'launcher.css')}}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def versions(checkout):
    values = {}
    for line in (checkout / 'installer/packaging/versions.env').read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, sep, value = line.partition('=')
        check(bool(sep) and key not in values and re.fullmatch(r'[A-Z0-9_]+', key)
              and re.fullmatch(r'[0-9][0-9A-Za-z.+~:-]*', value), 'invalid or repeated release manifest key')
        values[key] = value
    check((set(MODULES.values()) | {'NEXUS_SUITE_VERSION', 'NEXUS_LINUX_CLIENT_VERSION'}) <= values.keys(),
          'incomplete release manifest')
    return values


def field(package, name):
    return subprocess.check_output(['dpkg-deb', '-f', str(package), name], text=True).strip()


def inspect(package, standalone=None, checkout=ROOT):
    values = versions(checkout)
    version, client_version = values['NEXUS_SUITE_VERSION'], values['NEXUS_LINUX_CLIENT_VERSION']
    check(field(package, 'Package') == 'nexus-suite' and field(package, 'Version') == version
          and field(package, 'Architecture') == 'all', 'Suite identity or version drift')
    expected = {name: values[key] for name, key in MODULES.items()}
    provided = {item.strip() for item in field(package, 'Provides').split(',')}
    check(provided == {f'{name} (= {ver})' for name, ver in expected.items()}, 'Suite Provides drift')
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        subprocess.run(['dpkg-deb', '-x', str(package), str(root)], check=True)
        observed = json.loads((root / 'usr/share/doc/nexus-suite/component-versions.json').read_text())
        check(observed == expected, 'component version drift')
        downloads = root / 'usr/share/nexus-auth/downloads'
        client = downloads / 'nexus-linux-client.deb'
        check((downloads / 'nexus-linux-client.version').read_text() == client_version + '\n', 'client stamp drift')
        check(field(client, 'Package') == 'nexus-linux-client' and field(client, 'Version') == client_version
              and field(client, 'Architecture') == 'all', 'embedded client identity or version drift')
        digest = hashlib.sha256(client.read_bytes()).hexdigest()
        check((downloads / 'nexus-linux-client.deb.sha256').read_text() ==
              f'{digest}  nexus-linux-client_{client_version}_all.deb\n', 'embedded client checksum mismatch')
        if standalone is not None:
            check(client.read_bytes() == standalone.read_bytes(), 'standalone and embedded Linux Client differ')
        client_root = root / 'client-extracted'
        subprocess.run(['dpkg-deb', '-x', str(client), str(client_root)], check=True)
        check((client_root / 'usr/lib/nexus-linux-client/VERSION').read_text() == client_version + '\n',
              'client runtime version drift')
        for installed, source in FILES.items():
            check((root / installed).read_bytes() == (checkout / source).read_bytes(), 'archive/source drift: ' + installed)
        for name in ('nexus-maintenance', 'nexus-urbackup-install'):
            check(bool((root / 'usr/bin' / name).stat().st_mode & 0o111), name + ' not executable')
        html = (root / 'usr/share/nexus-web/index.html').read_text()
        check('nexus-component-launcher' not in html and 'nexus-components-launcher' not in html,
              'obsolete floating setup launcher is still active')
        compiled = '\n'.join(p.read_text(encoding='utf-8') for p in
                             (root / 'usr/share/nexus-web/assets').glob('*.js')
                             if not p.name.startswith('nexus-components-'))
        for token in ('Components & maintenance', 'Install optional components', 'admin/maintenance/status',
                      'Applications', 'APPLY REVIEWED TRANSACTION'):
            check(token in compiled, 'compiled console is missing integrated maintenance: ' + token)
    return {'suite': version, 'client': client_version, 'modules': expected,
            'embedded_client_sha256': digest, 'standalone_compared': standalone is not None,
            'source_files_compared': len(FILES), 'runtime_acceptance': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--client', type=Path, help='require byte-identical standalone Linux Client')
    args = parser.parse_args()
    print(json.dumps(inspect(args.package, args.client), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
