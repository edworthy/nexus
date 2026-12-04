#!/usr/bin/env python3
"""Verify Nexus minimal Suite Live ISO inventory from extracted SquashFS files.

Does not imply boot, Calamares installation, service runtime, data safety or
production readiness. It verifies only the *actual image* package database
and fixed embedded provenance/configuration.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

SPLIT = ('nexus-core', 'nexus-recovery', 'nexus-helper', 'nexus-auth',
         'nexus-web', 'nexus-welcome', 'nexus-headless')
REQUIRED = ('nexus-suite', 'firefox-esr', 'gdm3', 'gnome-shell', 'gnome-session',
            'gnome-control-center', 'gnome-terminal', 'nautilus', 'calamares')
BANNED_PREFIX = ('libreoffice', 'openoffice', 'onlyoffice', 'calligra', 'abiword',
                 'gnumeric', 'epiphany-browser', 'chromium', 'wps-office')
BANNED = {'task-gnome-desktop', 'gnome-core', 'gnome', 'nodejs', 'npm'}
MODULES = {
    'nexus-recovery': 'NEXUS_RECOVERY_VERSION',
    'nexus-core': 'NEXUS_CORE_VERSION',
    'nexus-helper': 'NEXUS_HELPER_VERSION',
    'nexus-auth': 'NEXUS_AUTH_VERSION',
    'nexus-web': 'NEXUS_WEB_VERSION',
    'nexus-welcome': 'NEXUS_WELCOME_DEV_VERSION',
}
HOMEPAGE = 'https://127.0.0.1:8768/console/'


def key_values(source: str) -> dict[str, str]:
    data = {}
    for line in source.splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        data[key] = value.strip().strip('"')
    return data


def installed_packages(source: str) -> dict[str, dict[str, str]]:
    result = {}
    for block in source.split('\n\n'):
        item = {}
        for line in block.splitlines():
            if line.startswith(' ') or ':' not in line:
                continue
            key, val = line.split(':', 1)
            item[key.strip()] = val.strip()
        name = item.get('Package', '')
        if name:
            if name in result:
                raise ValueError('Duplicate installed package stanza: ' + name)
            result[name] = item
    return result


def verify(status: str, release: str, manifest: str,
           firefox_policy: str, component_versions: str) -> dict:
    packages = installed_packages(status)
    versions = key_values(manifest)
    summary = key_values(release)
    if (summary.get('NEXUS_BUNDLE') != 'suite' or
            summary.get('NEXUS_INSTALL_PROFILE') != 'gnome' or
            summary.get('DEBIAN_CODENAME') != 'trixie' or
            summary.get('NEXUS_SUITE_VERSION') != versions.get('NEXUS_SUITE_VERSION')):
        raise ValueError('Invalid Suite GNOME release descriptor')
    for name in REQUIRED:
        item = packages.get(name)
        if not item or item.get('Status') != 'install ok installed':
            raise ValueError('Required Live image package missing: ' + name)
    if packages['nexus-suite'].get('Version') != versions['NEXUS_SUITE_VERSION']:
        raise ValueError('Wrong installed Nexus Suite package version')
    for name in SPLIT:
        item = packages.get(name)
        if item and item.get('Status') == 'install ok installed':
            raise ValueError('Conflicting modular Nexus package present: ' + name)
    for name, item in packages.items():
        if item.get('Status') != 'install ok installed':
            continue
        if name in BANNED or name.startswith(BANNED_PREFIX):
            raise ValueError('Non-minimal office, browser or developer package: ' + name)
    try:
        policy = json.loads(firefox_policy)
        homepage = policy['policies']['Homepage']
        supplied = json.loads(component_versions)
    except (ValueError, TypeError, KeyError) as e:
        raise ValueError('Malformed Suite browser or component metadata') from e
    if (homepage.get('URL') != HOMEPAGE or
            homepage.get('StartPage') != 'homepage' or
            homepage.get('Locked') is not False or
            policy['policies'].get('OverrideFirstRunPage') != '' or
            policy['policies'].get('OverridePostUpdatePage') != ''):
        raise ValueError('Firefox does not start at editable local Nexus Console')
    if not isinstance(supplied, dict) or set(supplied) != set(MODULES):
        raise ValueError('Suite module inventory does not include all six components')
    for component, version_name in MODULES.items():
        if supplied[component] != versions.get(version_name):
            raise ValueError('Wrong bundled component revision: ' + component)
    return {
        'result': 'suite_minimal_gnome_live_rootfs_verified',
        'validation_level': 'live_rootfs_metadata_only',
        'installed_debian_boot_and_calamares_verified': False,
        'suite_version': versions['NEXUS_SUITE_VERSION'],
        'module_versions': supplied,
        'required_packages': list(REQUIRED),
        'excluded_desktop_bundles_office_and_extra_browsers': True,
        'firefox_homepage': HOMEPAGE,
        'no_split_nexus_packages': True,
        'owner_enrolment': 'interactive_not_preconfigured',
        'privileged_actions': 'not_enabled_by_iso_builder',
        'production_ready': False,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument('--status', type=Path, required=True)
    p.add_argument('--release', type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--firefox-policy', type=Path, required=True)
    p.add_argument('--components', type=Path, required=True)
    p.add_argument('--output', type=Path)
    args = p.parse_args(argv)
    try:
        data = verify(args.status.read_text(encoding='utf-8'),
                      args.release.read_text(encoding='utf-8'),
                      args.manifest.read_text(encoding='utf-8'),
                      args.firefox_policy.read_text(encoding='utf-8'),
                      args.components.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError, KeyError) as e:
        print('Suite ISO verification failed: ' + str(e), file=sys.stderr)
        return 1
    output = json.dumps(data, indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.write_text(output, encoding='utf-8')
    print(output, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
