"""No-host-mutation Debian archive packaging and service hardening checks."""
import io
import json
import pathlib
import subprocess
import tarfile
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILD = ROOT / 'packaging/build-deb.sh'
MANIFEST = ROOT.parents[1] / 'installer/packaging/versions.env'


def declared_version(key):
    """Match the packaging source of truth rather than stale test literals."""
    matches = [line.split('=', 1)[1].strip()
               for line in MANIFEST.read_text(encoding='utf-8').splitlines()
               if line.startswith(key + '=')]
    if len(matches) != 1 or not matches[0]:
        raise AssertionError('Missing or repeated version manifest key: ' + key)
    return matches[0]


CORE_VERSION = declared_version('NEXUS_CORE_VERSION')


def output(*args):
    return subprocess.check_output(args)


def members(data):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
        return {m.name.removeprefix('./'): archive.extractfile(m).read() if m.isfile() else None
                for m in archive.getmembers()}


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls.tmp.name)
        subprocess.run(['sh', str(BUILD), str(cls.out)], check=True, capture_output=True)
        cls.package = cls.out / ('nexus-core_' + CORE_VERSION + '_all.deb')
        cls.data = members(output('dpkg-deb', '--fsys-tarfile', str(cls.package)))
        cls.control = members(output('dpkg-deb', '--ctrl-tarfile', str(cls.package)))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_binary_exists(self):
        self.assertTrue(self.package.is_file())
        self.assertGreater(self.package.stat().st_size, 3000)

    def test_package_metadata(self):
        self.assertEqual(output('dpkg-deb', '-f', str(self.package), 'Package').decode().strip(), 'nexus-core')
        self.assertEqual(output('dpkg-deb', '-f', str(self.package), 'Version').decode().strip(), CORE_VERSION)
        self.assertEqual(output('dpkg-deb', '-f', str(self.package), 'Architecture').decode().strip(), 'all')

    def test_installed_service_and_cli(self):
        self.assertIn('lib/systemd/system/nexus-core.service', self.data)
        self.assertIn('usr/bin/nexus-core-status', self.data)
        self.assertIn('usr/bin/nexus-backup-targets', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_urbackup.py', self.data)
        self.assertIn('usr/bin/nexus-urbackup-status', self.data)
        self.assertIn('exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_urbackup.py',
                      self.data['usr/bin/nexus-urbackup-status'].decode())
        self.assertIn('usr/bin/nexus-smb-plan', self.data)
        self.assertIn('usr/bin/nexus-smb-stage', self.data)
        for file in ('usr/bin/nexus-smbctl', 'usr/bin/nexus-smbaccess',
                     'usr/bin/nexus-smbrepo',
                     'usr/lib/nexus-core/nexus_smb_runtime.py',
                     'usr/lib/nexus-core/nexus_smb_access.py',
                     'usr/lib/nexus-core/nexus_smb_repository.py',
                     'lib/systemd/system/nexus-smb.service'):
            self.assertIn(file, self.data)
        smb_unit = self.data['lib/systemd/system/nexus-smb.service'].decode()
        self.assertIn('ExecStartPre=/usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_runtime.py verify-installed', smb_unit)
        self.assertIn('ExecStart=/usr/sbin/smbd --foreground --no-process-group --configfile=/etc/nexus-smb/smb.conf', smb_unit)
        self.assertNotIn('ExecStart=/usr/sbin/smbd --daemon', smb_unit)
        self.assertIn('ProtectSystem=strict', smb_unit)

        self.assertIn('usr/lib/nexus-core/nexus_smb_stage.py', self.data)
        self.assertIn('exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_stage.py',
                      self.data['usr/bin/nexus-smb-stage'].decode())
        self.assertIn('usr/lib/nexus-core/nexus_smb_plan.py', self.data)
        self.assertIn('exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_smb_plan.py',
                      self.data['usr/bin/nexus-smb-plan'].decode())
        self.assertIn('exec /usr/bin/python3 -I /usr/lib/nexus-core/nexus_backup_targets.py',
                      self.data['usr/bin/nexus-backup-targets'].decode())
        self.assertIn('usr/lib/nexus-core/nexus_core.py', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_telemetry.py', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_host_detail.py', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_network.py', self.data)
        self.assertNotIn('var/lib/nexus-core/state.sqlite3', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_disks.py', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_backup_targets.py', self.data)
        self.assertIn('usr/lib/nexus-core/nexus_disk_probe.py', self.data)
        self.assertIn('lib/systemd/system/nexus-disk-probe.timer', self.data)
        probe = self.data['lib/systemd/system/nexus-disk-probe.service'].decode()
        self.assertIn('Type=oneshot', probe)
        self.assertIn('RuntimeDirectoryPreserve=yes', probe)
        self.assertIn('NoNewPrivileges=yes', probe)
        postinst = self.control['postinst'].decode()
        self.assertNotIn('enable nexus-disk-probe.timer', postinst)

    def test_config_registered_as_conffile(self):
        self.assertEqual(self.control['conffiles'].decode().strip(), '/etc/nexus-core/config.json')
        conf = json.loads(self.data['etc/nexus-core/config.json'])
        self.assertEqual(conf['bind_host'], '127.0.0.1')
        self.assertEqual(conf['bind_port'], 8767)

    def test_systemd_hardening_and_state_dir(self):
        unit = self.data['lib/systemd/system/nexus-core.service'].decode()
        for token in ('DynamicUser=yes', 'StateDirectory=nexus-core', 'StateDirectoryMode=0700',
                      'ProtectSystem=strict', 'ProtectHome=yes', 'NoNewPrivileges=yes',
                      'UMask=0077', 'CapabilityBoundingSet=', 'ExecStart=/usr/bin/python3 -I'):
            with self.subTest(token=token):
                self.assertIn(token, unit)
        self.assertNotIn('0.0.0.0', unit)

    def test_lifecycle_scripts_no_wipe_or_forced_restart(self):
        for name in ('postinst', 'prerm', 'postrm'):
            self.assertIn(name, self.control)
            script = self.control[name].decode()
            for forbidden in ('rm -rf', 'mkfs.', 'wipefs', 'parted ', 'systemctl enable --now'):
                self.assertNotIn(forbidden, script)
            subprocess.run(['sh', '-n'], input=script.encode(), check=True)
        postinst = self.control['postinst'].decode()
        self.assertIn('deb-systemd-invoke try-restart nexus-core.service', postinst)
        self.assertIn('[ -d /run/systemd/system ]', postinst)

    def test_reproducibility(self):
        with tempfile.TemporaryDirectory() as target:
            subprocess.run(['sh', str(BUILD), target], check=True, capture_output=True)
            self.assertEqual(self.package.read_bytes(), (pathlib.Path(target) / self.package.name).read_bytes())

    def test_nonprivileged_state_cli(self):
        script = self.data['usr/bin/nexus-core-status'].decode()
        self.assertIn('127.0.0.1:8767', script)
        self.assertNotIn('sudo ', script)
        self.assertNotIn('password', script)


if __name__ == '__main__':
    unittest.main()
