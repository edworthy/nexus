"""B003 offline Debian package lifecycle and reproducibility tests.

This checks package archive semantics and helper invocation in sandboxed child
processes, *not* real apt install/upgrade on a booted systemd VM.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'installer/qa'))
from package_audit import audit_package

BUILDERS = {
    'nexus-recovery': ROOT / 'services/nexus-recovery/packaging/build-deb.sh',
    'nexus-welcome': ROOT / 'installer/packages/nexus-welcome/build-deb.sh',
    'nexus-headless': ROOT / 'installer/packages/nexus-headless/build-deb.sh',
}
VERSIONS = {'nexus-recovery':'0.1.0-3','nexus-welcome':'0.1.0-1','nexus-headless':'0.1.0-1'}


def entries(path, kind):
    data = subprocess.check_output(['dpkg-deb', '--'+kind+'-tarfile', str(path)])
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as arc:
        return {n.name.lstrip('./'): arc.extractfile(n).read() for n in arc.getmembers() if n.isfile()}


class B003Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='nexus-b003-deb-test-')
        cls.root = Path(cls.temp.name)
        cls.packages = {}
        for name, builder in BUILDERS.items():
            d1, d2 = cls.root / f'{name}-build-1', cls.root / f'{name}-build-2'
            d1.mkdir(); d2.mkdir()
            for d in (d1, d2):
                subprocess.run([str(builder), str(d)], check=True, capture_output=True, text=True)
            cls.packages[name] = (d1 / f'{name}_{VERSIONS[name]}_all.deb', d2 / f'{name}_{VERSIONS[name]}_all.deb')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_all_packages_have_central_versions(self):
        for name, (deb, _) in self.packages.items():
            output = subprocess.check_output(['dpkg-deb','-f',str(deb),'Version'],text=True).strip()
            self.assertEqual(output, VERSIONS[name])

    def test_packages_reproducible_from_same_source(self):
        for name, (a, b) in self.packages.items():
            self.assertEqual(hashlib.sha256(a.read_bytes()).digest(), hashlib.sha256(b.read_bytes()).digest(), name)

    def test_auditor_rejects_unknown_package(self):
        bad = self.root / 'not-a-deb.deb'
        bad.write_text('not a package')
        with self.assertRaises(subprocess.CalledProcessError):
            audit_package(bad)

    def test_auditor_validates_all_packages(self):
        for name, (deb, _) in self.packages.items():
            result = audit_package(deb)
            self.assertEqual(result['package'], name)
            self.assertEqual(result['version'], VERSIONS[name])
            self.assertFalse(result['installed_on_host'])

    def test_all_etc_files_are_conffiles(self):
        for name, (deb, _) in self.packages.items():
            data = entries(deb,'fsys')
            controls = entries(deb,'ctrl')
            etc = {'/'+path for path in data if path.startswith('etc/')}
            tracked = set(controls['conffiles'].decode().splitlines())
            self.assertEqual(etc, tracked, name)

    def test_configured_recovery_listens_only_on_loopback(self):
        data = entries(self.packages['nexus-recovery'][0], 'fsys')
        cfg = json.loads(data['etc/nexus-recovery/config.json'])
        self.assertEqual(cfg['boot_host'], '127.0.0.1')
        self.assertEqual(cfg['admin_host'], '127.0.0.1')

    def test_recovery_maint_scripts_never_delete_images(self):
        code = entries(self.packages['nexus-recovery'][0], 'ctrl')
        for name in ('postinst', 'prerm','postrm'):
            text = code[name].decode()
            self.assertNotIn('rm -rf', text)
            self.assertNotIn('mkfs.', text)
            self.assertNotIn('wipefs', text)
        self.assertIn('purge nexus-recovery.service', code['postrm'].decode())

    def test_recovery_upgrade_uses_try_restart_and_not_forced_start(self):
        text = entries(self.packages['nexus-recovery'][0],'ctrl')['postinst'].decode()
        self.assertIn('deb-systemd-invoke try-restart', text)
        self.assertIn('[ -d /run/systemd/system ]', text)
        self.assertIn('deb-systemd-helper update-state', text)
        self.assertIn('deb-systemd-helper --quiet was-enabled', text)
        self.assertIn('deb-systemd-invoke start', text)

    def _run_maintainer(self, scriptname, *args, disabled=False):
        base = self.root / f'mock-{scriptname}-{"disabled" if disabled else "enabled"}-{"-".join(args)}'
        bin_dir = base / 'bin'
        bin_dir.mkdir(parents=True, exist_ok=True)
        logfile = base / 'helpers.log'
        for helper in ('deb-systemd-helper','deb-systemd-invoke','systemctl'):
            f = bin_dir / helper
            f.write_text('#!/bin/sh\nprintf "%s %s\\n" "$(basename "$0")" "$*" >> "$NEXUS_TEST_LOG"\n'
                         'if [ "${NEXUS_TEST_DISABLED:-0}" = 1 ] && [ "$1" = --quiet ]; then exit 1; fi\nexit 0\n')
            f.chmod(0o755)
        source = entries(self.packages['nexus-recovery'][0], 'ctrl')[scriptname]
        script = base / 'script.sh'
        script.write_bytes(source);script.chmod(0o755)
        env = dict(os.environ, PATH=str(bin_dir)+os.pathsep+os.environ['PATH'],
                   NEXUS_TEST_LOG=str(logfile),NEXUS_TEST_DISABLED='1' if disabled else '0')
        subprocess.run(['/bin/sh',str(script),*args],check=True,env=env,capture_output=True,text=True)
        return logfile.read_text() if logfile.exists() else ''

    def test_first_install_enable_is_via_debian_helper(self):
        log = self._run_maintainer('postinst','configure')
        self.assertIn('deb-systemd-helper enable nexus-recovery.service', log)
        if Path('/run/systemd/system').is_dir():
            # Fake helper receives the call; no real service is started.
            self.assertIn('deb-systemd-invoke start nexus-recovery.service', log)
        else:
            self.assertNotIn('deb-systemd-invoke start', log)

    def test_upgrade_does_not_reenable_disabled_service(self):
        log = self._run_maintainer('postinst','configure','0.1.0-2',disabled=True)
        self.assertIn('deb-systemd-helper update-state nexus-recovery.service', log)
        self.assertNotIn('deb-systemd-helper enable nexus-recovery.service', log)
        self.assertNotIn('deb-systemd-invoke start', log)

    def test_remove_masks_and_purge_clears_helper_state(self):
        log = self._run_maintainer('postrm','remove')
        self.assertIn('deb-systemd-helper mask nexus-recovery.service',log)
        log = self._run_maintainer('postrm','purge')
        self.assertIn('deb-systemd-helper purge nexus-recovery.service',log)

    def test_operator_files_survive_archive_extraction(self):
        dest = self.root/'operator-data';image = dest/'var/lib/nexus-recovery/images/operator.ipxe'
        image.parent.mkdir(parents=True,exist_ok=True)
        image.write_text('operator-created - must never be overwritten')
        subprocess.run(['dpkg-deb','-x',str(self.packages['nexus-recovery'][0]),str(dest)],check=True)
        self.assertEqual(image.read_text(),'operator-created - must never be overwritten')

    def test_custom_configuration_kept_outside_package_script_mutations(self):
        scripts = entries(self.packages['nexus-recovery'][0],'ctrl')
        for k in ('postinst','prerm','postrm'):
            text = scripts[k].decode()
            self.assertNotIn('>/etc/nexus-recovery/config.json',text)
            self.assertNotIn('>/etc/nexus-recovery/images.json',text)
            self.assertNotIn('rm /etc/nexus-recovery/',text)

    def test_pre_alpha_has_no_docker_or_samba_privileged_control(self):
        for name,(deb,_) in self.packages.items():
            fs=entries(deb,'fsys')
            self.assertFalse(any(x.startswith('etc/samba/') or x.startswith('etc/docker/') for x in fs))


if __name__ == '__main__':
    unittest.main()
