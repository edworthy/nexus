#!/usr/bin/env python3
"""Confirm a Nexus development ISO's live squashfs really contains Nexus DEBs.

This is not an installed-system, boot or recovery test. The caller extracts the
package-status file and /etc/nexus-release from the ISO's /live/filesystem.squashfs.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys

BASE_COMPONENTS = ('nexus-recovery', 'nexus-core', 'nexus-helper', 'nexus-auth', 'nexus-web')
PROFILE_COMPONENT = {'gnome': 'nexus-welcome', 'headless': 'nexus-headless'}


def expected_versions(config: str, profile: str) -> dict[str, str]:
    if profile not in PROFILE_COMPONENT:
        raise ValueError('Unknown installer profile')
    mapping = {}
    for raw in config.splitlines():
        if not raw or raw.lstrip().startswith('#'):
            continue
        match = re.fullmatch(r'(NEXUS_[A-Z_]+_VERSION)=([0-9A-Za-z.+~-]+)', raw.strip())
        if match:
            mapping[match.group(1)] = match.group(2)
    packages = (*BASE_COMPONENTS, PROFILE_COMPONENT[profile])
    expected = {}
    for package in packages:
        key = ('NEXUS_WELCOME_DEV_VERSION' if package == 'nexus-welcome' else
               'NEXUS_' + package.removeprefix('nexus-').upper().replace('-', '_') + '_VERSION')
        if key not in mapping:
            raise ValueError('Missing version manifest key: ' + key)
        expected[package] = mapping[key]
    return expected


def parse_deb_status(status: str) -> dict[str, dict[str, str]]:
    """Read installed stanzas, not mere package-presence or status: deinstall."""
    result = {}
    for stanza in re.split(r'\n\s*\n', status):
        fields = {}
        for line in stanza.splitlines():
            if line.startswith(' ') or ':' not in line:
                continue
            key, value = line.split(':', 1)
            fields[key] = value.strip()
        package = fields.get('Package', '')
        if package.startswith('nexus-'):
            if package in result:
                raise ValueError('Duplicate Nexus package stanza')
            result[package] = fields
    return result


def inspect(status: str, release: str, versions: str, profile: str) -> dict:
    expected = expected_versions(versions, profile)
    installed = parse_deb_status(status)
    observed = {}
    for package, version in expected.items():
        info = installed.get(package)
        if info is None:
            raise ValueError('Missing Nexus package from ISO live filesystem: ' + package)
        if info.get('Status') != 'install ok installed':
            raise ValueError('Nexus package not successfully installed: ' + package)
        if info.get('Version') != version:
            raise ValueError('Nexus package version mismatch: ' + package + ': ' + str(info.get('Version')))
        observed[package] = info['Version']
    # Profile must include only its own launcher; never install both GUI & headless
    # startup conffiles into a single variant.
    other = PROFILE_COMPONENT['headless' if profile == 'gnome' else 'gnome']
    if other in installed and installed[other].get('Status') == 'install ok installed':
        raise ValueError('Wrong Nexus profile package included: ' + other)
    required_release = {'NEXUS_BUNDLE': 'development',
                        'NEXUS_INSTALL_PROFILE': profile,
                        'DEBIAN_CODENAME': 'trixie'}
    parsed_release = {}
    for line in release.splitlines():
        if '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            parsed_release[key] = value.strip().strip('"')
    for key, val in required_release.items():
        if parsed_release.get(key) != val:
            raise ValueError('Wrong ISO release descriptor: ' + key)
    return {'result': 'development_packages_present_in_live_squashfs',
            'validation_level': 'live_rootfs_only_no_installed_system_validation',
            'installed_system_boot_verified': False,
            'profile': profile,
            'package_versions': observed,
            'all_expected_packages_installed_in_live_image': True,
            'upstream_Debian_release': parsed_release.get('DEBIAN_BASELINE')}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--status', type=Path, required=True)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--versions', type=Path, required=True)
    parser.add_argument('--profile', choices=PROFILE_COMPONENT, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    try:
        result = inspect(args.status.read_text(encoding='utf-8'),
                         args.release.read_text(encoding='utf-8'),
                         args.versions.read_text(encoding='utf-8'), args.profile)
    except (OSError, UnicodeError, ValueError) as exc:
        print('Development ISO package verification failed: ' + str(exc), file=sys.stderr)
        return 1
    report = json.dumps(result, indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.write_text(report, encoding='utf-8')
    print(report, end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
