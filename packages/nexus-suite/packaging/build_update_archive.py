#!/usr/bin/env python3
"""Create the owner-uploadable ZIP for a Nexus Suite server update."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import zipfile

VERSION = re.compile(r'[0-9A-Za-z.+:~_-]{1,128}\Z')
MAX_DEB_BYTES = 150 * 1024 * 1024


def package_fields(path: Path) -> tuple[str, str, str]:
    fields = [
        subprocess.run(
            ['/usr/bin/dpkg-deb', '-f', str(path), key],
            check=True, capture_output=True, text=True,
            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}).stdout.strip()
        for key in ('Package', 'Version', 'Architecture')
    ]
    if (fields[0] != 'nexus-suite' or
            not VERSION.fullmatch(fields[1]) or fields[2] != 'all'):
        raise ValueError('Input must be an Architecture: all nexus-suite package.')
    return fields[0], fields[1], fields[2]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('deb', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    deb = args.deb
    if deb.is_symlink() or not deb.is_file():
        raise ValueError('Input DEB must be a regular file, not a symlink.')
    if deb.stat().st_size <= 0 or deb.stat().st_size > MAX_DEB_BYTES:
        raise ValueError('Input DEB is empty or exceeds the 150 MiB upload limit.')
    package, version, architecture = package_fields(deb)
    args.destination.mkdir(parents=True, exist_ok=True)
    archive_name = f'nexus-suite-update_{version}.zip'
    archive_path = args.destination / archive_name
    manifest = {
        'format': 'nexus_server_update_v1',
        'package': package,
        'version': version,
        'architecture': architecture,
        'filename': 'nexus-suite.deb',
        'sha256': sha256(deb),
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')
    fd, temporary = tempfile.mkstemp(prefix='.nexus-update-', suffix='.zip', dir=args.destination)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            info = zipfile.ZipInfo('manifest.json', (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            archive.writestr(info, manifest_bytes)
            archive.write(deb, arcname='nexus-suite.deb', compress_type=zipfile.ZIP_STORED)
        with open(temporary, 'rb') as output:
            os.fsync(output.fileno())
        os.replace(temporary, archive_path)
        digest = sha256(archive_path)
        checksum = args.destination / (archive_name + '.sha256')
        checksum_tmp = checksum.with_name('.' + checksum.name + '.tmp')
        checksum_tmp.write_text(f'{digest}  {archive_name}\n', encoding='ascii')
        checksum_tmp.replace(checksum)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    print(f'Built update ZIP: {archive_path}')
    print(f'SHA-256: {digest}')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise SystemExit(f'Update ZIP build failed: {exc}')
