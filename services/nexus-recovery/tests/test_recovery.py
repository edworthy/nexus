import hashlib
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

MODULE = Path(__file__).resolve().parents[1] / 'src' / 'nexus_recovery.py'
spec = importlib.util.spec_from_file_location('nexus_recovery', MODULE)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class TestRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.cfg = app.DEFAULT_CONFIG.copy()
        self.cfg.update({'image_dir': str(base / 'images'),
                         'manifest': str(base / 'images.json'),
                         'web_file': str(base / 'index.html'),
                         'admin_port': 8765, 'boot_port': 8766})
        (base / 'images').mkdir()
        (base / 'index.html').write_text('<h1>Nexus test</h1>')
        (base / 'images.json').write_text('[]')
        self.base = base

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_is_loopback_only(self):
        self.assertEqual(self.cfg['admin_host'], '127.0.0.1')
        self.assertEqual(self.cfg['boot_host'], '127.0.0.1')

    def test_cannot_expose_admin_bind(self):
        f = self.base / 'config.json'
        f.write_text(json.dumps({'admin_host': '0.0.0.0'}))
        with self.assertRaises(ValueError):
            app.load_config(str(f))

    def test_reject_bad_advertised_host(self):
        f = self.base / 'config.json'
        f.write_text(json.dumps({'advertise_host': 'evil;reboot'}))
        with self.assertRaises(ValueError):
            app.load_config(str(f))

    def test_ipxe_only_safe_menu_when_empty(self):
        script = app.ipxe_menu(self.cfg).decode()
        self.assertTrue(script.startswith('#!ipxe\n'))
        self.assertIn('No approved recovery images published', script)
        self.assertIn('item exit', script)
        self.assertNotIn('kernel ', script)
        self.assertNotIn('imgfetch', script)

    def test_manifest_hash_and_operator_approval(self):
        path = self.base / 'images' / 'tested.ipxe'
        payload = b'#!ipxe\necho Recovery fixture only\n'
        path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        entry = {'id': 'test_rear', 'file': 'tested.ipxe',
                 'label': 'Lab tested ReaR rescue', 'sha256': digest}
        (self.base / 'images.json').write_text(json.dumps([entry]))
        self.assertEqual(app.read_images(self.cfg), [])
        entry['approved'] = True
        (self.base / 'images.json').write_text(json.dumps([entry]))
        self.assertEqual(len(app.read_images(self.cfg)), 1)
        self.assertIn('chain ${nexus_base}/images/tested.ipxe', app.ipxe_menu(self.cfg).decode())
        path.write_bytes(b'#!ipxe\necho tampered\n')
        self.assertEqual(app.read_images(self.cfg), [])

    def test_invalid_manifest_paths(self):
        (self.base / 'images.json').write_text(json.dumps([
            {'approved': True, 'id': 'safe', 'file': '../outside.ipxe',
             'label': 'Untrusted', 'sha256': 'a' * 64},
            {'approved': True, 'id': 'inject\nreboot', 'file': 'safe.ipxe',
             'label': 'Unsafe', 'sha256': 'a' * 64}]))
        self.assertEqual(app.read_images(self.cfg), [])

    def test_http_listener_separation(self):
        admin, boot = app.create_servers({**self.cfg, 'admin_port': 0, 'boot_port': 0})
        threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (admin, boot)]
        for t in threads:
            t.start()
        try:
            base_admin = 'http://127.0.0.1:%d' % admin.server_address[1]
            base_boot = 'http://127.0.0.1:%d' % boot.server_address[1]
            with urlopen(base_admin + '/api/v1/status') as response:
                obj = json.load(response)
                self.assertEqual(obj['images_approved'], 0)
                self.assertEqual(obj['pxe_tftp'], 'not installed')
                self.assertFalse(obj['recovery_tested'])
                self.assertIn('interfaces', obj['host'])
            with urlopen(base_boot + '/boot.ipxe') as response:
                self.assertTrue(response.read().startswith(b'#!ipxe'))
            for url in (base_boot + '/api/v1/status',
                        base_boot + '/', base_admin + '/boot.ipxe'):
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(url)
                self.assertEqual(ctx.exception.code, 404)
        finally:
            for server in (admin, boot):
                server.shutdown()
                server.server_close()
            for t in threads:
                t.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
