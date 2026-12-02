"""B002 GNOME/headless profile staging and security checks (no ISO produced)."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / 'installer' / 'build-iso.sh'


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='nexus-b002-')
        cls.workspace = Path(cls.tmp.name) / 'workspace'
        cls.env = dict(os.environ, NEXUS_WORKDIR=str(cls.workspace))
        cls.gnome = subprocess.run([str(BUILDER), '--prepare'], env=cls.env, capture_output=True, text=True)
        cls.headless = subprocess.run([str(BUILDER), '--prepare', '--profile', 'headless'], env=cls.env, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_both_variants_stage_successfully(self):
        self.assertEqual(self.gnome.returncode, 0, self.gnome.stderr)
        self.assertEqual(self.headless.returncode, 0, self.headless.stderr)
        self.assertTrue((self.workspace / 'live/config/packages.chroot/nexus-welcome_0.1.0-1_all.deb').exists())
        self.assertTrue((self.workspace / 'live-headless/config/packages.chroot/nexus-headless_0.1.0-1_all.deb').exists())

    def test_distinct_iso_names_and_staging_directories(self):
        g = (self.workspace / 'BUILD-INFO.txt').read_text()
        self.assertIn('headless', g)
        text = BUILDER.read_text()
        self.assertIn('LIVE="$WORKDIR/live-headless"', text)
        self.assertIn('nexus-${BASELINE}-${PROFILE}-amd64-${VERSION}.iso', text)

    def test_headless_has_no_desktop_packages(self):
        d = self.workspace / 'live-headless/config/package-lists'
        self.assertTrue((d / 'headless.list.chroot').is_file())
        self.assertTrue((d / 'firmware.list.chroot').is_file())
        self.assertFalse((d / 'desktop.list.chroot').exists())
        src = (d / 'headless.list.chroot').read_text()
        pkgs = [s.strip() for s in src.splitlines() if s.strip() and not s.strip().startswith('#')]
        self.assertIn('linux-image-amd64', pkgs)
        self.assertIn('network-manager', pkgs)
        for unwanted in ('task-gnome-desktop', 'gnome-shell', 'calamares', 'calamares-settings-debian',
                         'openssh-server', 'xrdp', 'gdm3'):
            self.assertNotIn(unwanted, pkgs)

    def test_gnome_has_no_headless_helper(self):
        d = self.workspace / 'live/config/packages.chroot'
        self.assertTrue((d / 'nexus-welcome_0.1.0-1_all.deb').exists())
        self.assertFalse(list(d.glob('nexus-headless_*.deb')))
        self.assertTrue((self.workspace / 'live/config/package-lists/desktop.list.chroot').exists())
        self.assertFalse((self.workspace / 'live/config/package-lists/headless.list.chroot').exists())

    def test_headless_package_only_selected(self):
        d = self.workspace / 'live-headless/config/packages.chroot'
        self.assertTrue((d / 'nexus-recovery_0.1.0-2_all.deb').exists())
        self.assertTrue((d / 'nexus-headless_0.1.0-1_all.deb').exists())
        self.assertFalse(list(d.glob('nexus-welcome_*.deb')))

    def test_release_metadata_marks_profile(self):
        g = (self.workspace / 'live/config/includes.chroot/etc/nexus-release').read_text()
        h = (self.workspace / 'live-headless/config/includes.chroot/etc/nexus-release').read_text()
        self.assertIn('NEXUS_INSTALL_PROFILE="gnome"', g)
        self.assertIn('NEXUS_INSTALL_PROFILE="headless"', h)
        self.assertIn('DEBIAN_CODENAME="trixie"', h)

    def test_headless_package_control_and_files(self):
        pkg = self.workspace / 'dist/nexus-headless_0.1.0-1_all.deb'
        self.assertTrue(pkg.is_file())
        control = subprocess.check_output(['dpkg-deb', '-f', str(pkg)], text=True)
        self.assertIn('Architecture: all', control)
        self.assertIn('Package: nexus-headless', control)
        self.assertNotIn('openssh-server', control)
        names = subprocess.check_output(['dpkg-deb', '-c', str(pkg)], text=True)
        self.assertIn('./usr/bin/nexus-status', names)
        self.assertIn('./etc/profile.d/90-nexus-headless.sh', names)
        self.assertNotIn('sshd_config', names)

    def test_headless_login_script_never_changes_system(self):
        pkg = str(self.workspace / 'dist/nexus-headless_0.1.0-1_all.deb')
        data = subprocess.check_output(['dpkg-deb', '--fsys-tarfile', pkg])
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
            hint = archive.extractfile('./etc/profile.d/90-nexus-headless.sh').read().decode()
            cli = archive.extractfile('./usr/bin/nexus-status').read().decode()
        self.assertIn('run nexus-status', hint)
        self.assertIn('case $- in', hint)
        self.assertIn('127.0.0.1:8765', cli)
        self.assertIn('urllib.request', cli)
        for forbidden in ('mkfs', 'wipefs', 'parted ', 'systemctl enable', 'systemctl start', 'sudo ',
                          'useradd', 'passwd ', 'ssh-keygen'):
            self.assertNotIn(forbidden, hint + cli)
        subprocess.run(['sh', '-n'], input=hint, text=True, check=True)
        compile(cli, 'nexus-status', 'exec')

    def test_status_command_reads_actual_recovery_host_object(self):
        import contextlib
        from unittest import mock
        pkg = str(self.workspace / 'dist/nexus-headless_0.1.0-1_all.deb')
        data = subprocess.check_output(['dpkg-deb', '--fsys-tarfile', pkg])
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
            cli = archive.extractfile('./usr/bin/nexus-status').read().decode()
        ns = {'__name__': 'nexus_status_test'}
        exec(compile(cli, 'nexus-status', 'exec'), ns)
        payload = json.dumps({'host': {'hostname': 'debian-13-test',
                                       'uptime_seconds': 105,
                                       'memory_available_bytes': 2147483648},
                              'recovery_tested': False}).encode()
        capture = io.StringIO()
        fake_url = mock.Mock(return_value=io.BytesIO(payload))
        ns['urlopen'] = fake_url
        with contextlib.redirect_stdout(capture):
            self.assertEqual(ns['main'](), 0)
        fake_url.assert_called_once_with('http://127.0.0.1:8765/api/v1/status', timeout=2)
        self.assertIn('hostname: debian-13-test', capture.getvalue())
        self.assertIn('Restore tested: NO', capture.getvalue())

    def test_invalid_profile_rejected_before_touching_disks(self):
        for extra in (['--profile', 'unsafe'], ['--profile'], ['--profile', 'gnome', 'extra']):
            proc = subprocess.run([str(BUILDER), '--prepare', *extra], env=self.env,
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertTrue('profile' in proc.stderr.lower() or 'arguments' in proc.stderr.lower())

    def test_headless_iso_not_falsely_claimed(self):
        output = self.workspace / 'dist/nexus-13.8.0-headless-amd64-0.1.0-alpha1.iso'
        self.assertFalse(output.exists())
        proc = subprocess.run([str(BUILDER), '--verify-iso', '--profile', 'headless'], env=self.env,
                              capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('ISO is missing', proc.stderr)

    def test_two_independent_live_build_trees(self):
        a = (self.workspace / 'live/config/hooks/live/0950-nexus-enable.hook.chroot').read_text()
        b = (self.workspace / 'live-headless/config/hooks/live/0950-nexus-enable.hook.chroot').read_text()
        self.assertEqual(a, b)
        self.assertNotIn('systemctl start', b)

    def test_headless_docker_dispatch_forwards_profile(self):
        with tempfile.TemporaryDirectory(prefix='nexus-headless-docker-') as tmp:
            base = Path(tmp)
            fakeos = base / 'os-release'
            fakeos.write_text('ID=ubuntu\nVERSION_CODENAME=resolute\n')
            bindir = base / 'bin'
            bindir.mkdir()
            log = base / 'docker.log'
            docker = bindir / 'docker'
            docker.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$NEXUS_FAKE_DOCKER_LOG"\nexit 0\n')
            docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
            env = dict(self.env, NEXUS_WORKDIR=str(base / 'space with spaces'),
                       NEXUS_OS_RELEASE_FILE=str(fakeos), NEXUS_FAKE_DOCKER_LOG=str(log),
                       PATH=str(bindir) + os.pathsep + os.environ['PATH'])
            proc = subprocess.run([str(BUILDER), '--build', '--profile', 'headless'], env=env,
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)  # No ISO: fail closed.
            lines = log.read_text().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertIn('--profile headless', lines[2])
            self.assertIn('--build-native', lines[2])
            self.assertIn('target=/nexus-src,readonly', lines[2])
            self.assertIn('ISO + checksum + QA', proc.stderr)

    def test_profile_diagnostics(self):
        proc = subprocess.run([str(BUILDER), '--doctor', '--profile', 'headless'],
                              capture_output=True, text=True, env=self.env, check=True)
        self.assertIn('Profile: headless', proc.stdout)

    def test_installer_is_safe_by_default(self):
        script = BUILDER.read_text()
        self.assertIn('--debian-installer live', script)
        self.assertIn('--bootloaders "syslinux grub-efi"', script)
        self.assertIn('ISO_VOLUME', script)
        self.assertNotIn('auto-partition', script)


if __name__ == '__main__':
    unittest.main()
