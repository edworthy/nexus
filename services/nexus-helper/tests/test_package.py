"""B005 DEB and systemd hardening checks; uses isolated temporary directories."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]


def command(*items):
    return subprocess.check_output(items)


def archive(data):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as fp:
        return {m.name.removeprefix('./'): fp.extractfile(m).read() if m.isfile() else None
                for m in fp.getmembers()}


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.tmp.name)
        subprocess.run(['sh', str(ROOT / 'packaging/build-deb.sh'), str(cls.directory)], check=True,
                       capture_output=True)
        cls.deb = cls.directory / 'nexus-helper_0.1.0-1_all.deb'
        cls.payload = archive(command('dpkg-deb', '--fsys-tarfile', str(cls.deb)))
        cls.meta = archive(command('dpkg-deb', '--ctrl-tarfile', str(cls.deb)))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_package_metadata(self):
        self.assertEqual(command('dpkg-deb', '-f', str(self.deb), 'Package').decode().strip(), 'nexus-helper')
        self.assertEqual(command('dpkg-deb', '-f', str(self.deb), 'Version').decode().strip(), '0.1.0-1')
        self.assertEqual(command('dpkg-deb', '-f', str(self.deb), 'Architecture').decode().strip(), 'all')

    def test_service_cli_and_config(self):
        for f in ('usr/lib/nexus-helper/nexus_helper.py', 'usr/bin/nexus-helperctl',
                  'etc/nexus-helper/config.json', 'lib/systemd/system/nexus-helper.service'):
            self.assertIn(f, self.payload)
        self.assertEqual(self.meta['conffiles'].decode().strip(), '/etc/nexus-helper/config.json')
        cfg = json.loads(self.payload['etc/nexus-helper/config.json'])
        self.assertEqual(cfg['socket_path'], '/run/nexus-helper/control.sock')

    def test_root_only_hardened_opt_in_unit(self):
        s = self.payload['lib/systemd/system/nexus-helper.service'].decode()
        for item in ('User=root', 'Group=root', 'RuntimeDirectoryMode=0700',
                     'LogsDirectoryMode=0700', 'ProtectSystem=strict',
                     'NoNewPrivileges=yes', 'RestrictAddressFamilies=AF_UNIX',
                     'CapabilityBoundingSet=', 'UMask=0077', 'ExecStart=/usr/bin/python3 -I'):
            with self.subTest(item=item):
                self.assertIn(item, s)
        self.assertNotIn('AF_INET', s)
        self.assertIn('WantedBy=multi-user.target', s)

    def test_no_autostart_or_data_wipe(self):
        for name in ('postinst', 'prerm', 'postrm'):
            script = self.meta[name].decode()
            subprocess.run(['sh', '-n'], input=script.encode(), check=True)
            for forbidden in ('systemctl enable --now', 'deb-systemd-invoke start',
                              'rm -rf', 'mkfs.', 'wipefs', 'parted '):
                self.assertNotIn(forbidden, script)
        self.assertNotIn('deb-systemd-helper enable', self.meta['postinst'].decode())

    def test_reproducible_deb_archive(self):
        with tempfile.TemporaryDirectory() as other:
            subprocess.run(['sh', str(ROOT / 'packaging/build-deb.sh'), other], check=True, capture_output=True)
            self.assertEqual(hashlib.sha256(self.deb.read_bytes()).digest(),
                             hashlib.sha256((Path(other) / self.deb.name).read_bytes()).digest())

    def test_package_policy_auditor(self):
        completed = subprocess.run(['python3', str(REPO / 'installer/qa/package_audit.py'), str(self.deb)],
                                   capture_output=True, text=True, check=True)
        result = json.loads(completed.stdout)
        self.assertEqual(result['packages'][0]['package'], 'nexus-helper')
        self.assertEqual(result['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
