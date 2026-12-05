"""B006 DEB inspection, service non-autostart, offline build and safety tests."""
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
BUILD = HERE / 'packaging/build-deb.sh'
MANIFEST = HERE.parents[1] / 'installer/packaging/versions.env'


def declared_version(key):
    """Read the same revision as the real package builder."""
    matches = [line.split('=', 1)[1].strip()
               for line in MANIFEST.read_text(encoding='utf-8').splitlines()
               if line.startswith(key + '=')]
    if len(matches) != 1 or not matches[0]:
        raise AssertionError('Missing or repeated version manifest key: ' + key)
    return matches[0]


AUTH_VERSION = declared_version('NEXUS_AUTH_VERSION')


def members(data):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
        return {m.name.removeprefix('./'): (m, archive.extractfile(m).read() if m.isfile() else None)
                for m in archive.getmembers()}


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name)
        subprocess.run([str(BUILD), str(cls.out)], check=True, capture_output=True)
        cls.file = cls.out / ('nexus-auth_' + AUTH_VERSION + '_all.deb')
        cls.data = members(subprocess.check_output(['dpkg-deb','--fsys-tarfile',str(cls.file)]))
        cls.ctrl = members(subprocess.check_output(['dpkg-deb','--ctrl-tarfile',str(cls.file)]))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_package_exists(self):
        self.assertTrue(self.file.is_file())
        self.assertGreater(self.file.stat().st_size, 4000)

    def test_control_metadata_and_dependencies(self):
        for name, value in [('Package','nexus-auth'),('Version',AUTH_VERSION),('Architecture','all')]:
            self.assertEqual(subprocess.check_output(['dpkg-deb','-f',str(self.file),name]).decode().strip(),value)
        requires = subprocess.check_output(['dpkg-deb','-f',str(self.file),'Depends']).decode()
        self.assertIn('openssl', requires)
        self.assertIn('python3', requires)
        self.assertNotIn('docker', requires)

    def test_no_embedded_identity_or_user_state(self):
        self.assertNotIn('var/lib/nexus-auth', self.data)
        self.assertNotIn('https.key', self.data)
        self.assertNotIn('auth.sqlite3', self.data)
        self.assertNotIn('bootstrap.token', self.data)
        self.assertIn('usr/bin/nexus-auth-setup', self.data)
        self.assertIn('usr/lib/nexus-auth/nexus_urbackup_clients.py', self.data)
        self.assertIn('usr/bin/nexus-urbackup-clients', self.data)
        self.assertEqual(self.data['usr/bin/nexus-urbackup-clients'][0].mode & 0o777,0o755)
        script=self.data['usr/bin/nexus-urbackup-clients'][1].decode()
        self.assertIn('python3 -I /usr/lib/nexus-auth/nexus_urbackup_clients.py',script)
        self.assertNotIn('password=',script)

    def test_maintainer_scripts_never_start_on_install(self):
        scripts = {s:self.ctrl[s][1].decode() for s in ('postinst','prerm','postrm')}
        for name, script in scripts.items():
            for forbidden in ('mkfs.','wipefs','parted ','rm -rf','systemctl enable --now','chmod 777'):
                self.assertNotIn(forbidden, script)
            subprocess.run(['sh','-n'],input=script.encode(),check=True)
        self.assertIn('if [ -n "${2:-}" ]',scripts['postinst'])
        self.assertIn('deb-systemd-invoke try-restart',scripts['postinst'])
        self.assertNotIn('deb-systemd-helper enable',scripts['postinst'])

    def test_unit_private_loopback_and_no_privileged_access(self):
        unit = self.data['lib/systemd/system/nexus-auth.service'][1].decode()
        for value in ('DynamicUser=yes','StateDirectory=nexus-auth','StateDirectoryMode=0700',
                      'NoNewPrivileges=yes','ProtectSystem=strict','PrivateDevices=yes',
                      'CapabilityBoundingSet=','UMask=0077','ExecStart=/usr/bin/python3 -I'):
            self.assertIn(value,unit)
        self.assertNotIn('User=root',unit)
        self.assertNotIn('nexus-helper',unit)

    def test_conffile_and_config_local_only(self):
        self.assertEqual(self.ctrl['conffiles'][1].decode().strip(),'/etc/nexus-auth/config.json')
        config = json.loads(self.data['etc/nexus-auth/config.json'][1])
        self.assertEqual(config['bind_host'],'127.0.0.1')
        self.assertEqual(config['bind_port'],8768)

    def test_install_paths_and_permissions(self):
        for path,(item,_) in self.data.items():
            if path.startswith('usr') or path.startswith('etc') or path.startswith('lib'):
                self.assertEqual(item.mode & 0o6000,0)
                self.assertFalse(item.issym())
                self.assertFalse(item.islnk())
                self.assertFalse(item.ischr())
        self.assertEqual(self.data['usr/bin/nexus-auth-setup'][0].mode & 0o777,0o755)

    def test_root_setup_cli_pins_local_cert(self):
        source=self.data['usr/bin/nexus-auth-setup'][1].decode()
        self.assertIn('ssl.create_default_context(cafile=',source)
        self.assertIn('os.geteuid() != 0',source)
        self.assertIn('getpass.getpass',source)
        self.assertIn('https://127.0.0.1:',source)
        self.assertNotIn('CERT_NONE',source)
        self.assertNotIn('_create_unverified_context',source)

    def test_service_source_has_no_root_helper_imports(self):
        source=self.data['usr/lib/nexus-auth/nexus_auth.py'][1].decode()
        self.assertNotIn('nexus_helperctl',source)
        self.assertNotIn('systemctl',source)
        self.assertNotIn('shell=True',source)
        self.assertNotIn('0.0.0.0', json.dumps(json.loads(self.data['etc/nexus-auth/config.json'][1])))

    def test_reproducible(self):
        with tempfile.TemporaryDirectory() as target:
            subprocess.run([str(BUILD),target],check=True,capture_output=True)
            self.assertEqual(self.file.read_bytes(),(Path(target)/self.file.name).read_bytes())


if __name__=='__main__':
    unittest.main()
