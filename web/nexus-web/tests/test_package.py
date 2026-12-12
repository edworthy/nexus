"""B007: static web DEB must be nonprivileged, reproducible and only compiled assets."""
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
BUILD = HERE / 'packaging/build-deb.sh'
MANIFEST = HERE.parents[1] / 'installer/packaging/versions.env'


def declared_version(key):
    values = [line.split('=', 1)[1].strip()
              for line in MANIFEST.read_text(encoding='utf-8').splitlines()
              if line.startswith(key + '=')]
    if len(values) != 1 or not values[0]:
        raise AssertionError('Missing or repeated version manifest key: ' + key)
    return values[0]


WEB_VERSION = declared_version('NEXUS_WEB_VERSION')
AUTH_VERSION = declared_version('NEXUS_AUTH_VERSION')


def contents(archive_bytes):
    with tarfile.open(fileobj=io.BytesIO(archive_bytes),mode='r:') as tar:
        return {m.name.removeprefix('./'):tar.extractfile(m).read() if m.isfile() else None
                for m in tar.getmembers()}


class WebDebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.build_dir=Path(cls.tmp.name)
        cls.staging=HERE/'dist'
        cls.existed=cls.staging.exists()
        if not cls.existed:
            (cls.staging/'assets').mkdir(parents=True)
            (cls.staging/'index.html').write_text('<!doctype html><script type="module" src="/console/assets/index-12345.js"></script><link href="/console/assets/index-12345.css" rel="stylesheet">')
            (cls.staging/'assets'/'index-12345.js').write_text('console.log("fixture")')
            (cls.staging/'assets'/'index-12345.css').write_text('body{}')
            import shutil
            shutil.copy2(HERE/'public'/'components-setup.html', cls.staging/'components-setup.html')
            for source in (HERE/'public'/'assets').glob('nexus-components-*'):
                shutil.copy2(source, cls.staging/'assets'/source.name)
        subprocess.run(['sh',str(BUILD),str(cls.build_dir)],check=True,capture_output=True)
        cls.deb=cls.build_dir/('nexus-web_' + WEB_VERSION + '_all.deb')
        cls.data=contents(subprocess.check_output(['dpkg-deb','--fsys-tarfile',str(cls.deb)]))
        cls.control=contents(subprocess.check_output(['dpkg-deb','--ctrl-tarfile',str(cls.deb)]))

    @classmethod
    def tearDownClass(cls):
        if not cls.existed:
            import shutil
            shutil.rmtree(cls.staging)
        cls.tmp.cleanup()

    def test_only_compiled_static_content_and_no_credentials(self):
        self.assertIn('usr/share/nexus-web/index.html',self.data)
        self.assertIn('usr/share/nexus-web/components-setup.html',self.data)
        for name in ('setup.js', 'setup.css', 'launcher.js', 'launcher.css'):
            self.assertIn('usr/share/nexus-web/assets/nexus-components-'+name,self.data)
        assets=[x for x in self.data if x.startswith('usr/share/nexus-web/assets/') and x.endswith(('.js','.css'))]
        self.assertTrue(assets)
        self.assertFalse(any('etc/' in x or 'var/lib' in x or 'private' in x for x in self.data))

    def test_no_auto_start_or_service_unit(self):
        self.assertNotIn('postinst',self.control)
        self.assertFalse(any('.service' in x for x in self.data))
        self.assertNotIn('conffiles',self.control)

    def test_archive_requires_auth_version(self):
        metadata=subprocess.check_output(['dpkg-deb','-f',str(self.deb),'Depends']).decode()
        self.assertIn('nexus-auth (>= ' + AUTH_VERSION + ')',metadata)

    def test_reproducible(self):
        with tempfile.TemporaryDirectory() as dest:
            subprocess.run(['sh',str(BUILD),dest],check=True,capture_output=True)
            self.assertEqual(self.deb.read_bytes(),(Path(dest)/self.deb.name).read_bytes())

    def test_no_dev_source_or_external_html_scripts(self):
        html=self.data['usr/share/nexus-web/index.html'].decode()
        self.assertIn('/console/assets/',html)
        self.assertNotIn('http://',html)
        self.assertNotIn('https://',html)
        self.assertNotIn('/src/',html)

if __name__=='__main__':unittest.main()
