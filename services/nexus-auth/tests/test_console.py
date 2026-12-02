"""B007: local HTTPS static asset exposure cannot bypass authenticated API."""
from __future__ import annotations
from pathlib import Path
import http.client
import importlib.util
import json
import os
import ssl
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('nexus_auth', ROOT / 'src/nexus_auth.py')
auth=importlib.util.module_from_spec(spec)
spec.loader.exec_module(auth)

class LocalConsole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.web=cls.root/'web'
        (cls.web/'assets').mkdir(parents=True)
        (cls.web/'index.html').write_text('<html><body>Public local login shell</body></html>')
        (cls.web/'assets'/'index-ABC123.js').write_text('console.log("nexus login shell")')
        (cls.web/'assets'/'index-DEF456.css').write_text('body{background:#fff}')
        cls.patch=mock.patch.object(auth,'WEB_ROOT',cls.web)
        cls.patch.start()
        cls.store=auth.Store(cls.root/'state')
        ctx=auth._certificate(cls.store.dir)
        cls.server=auth.make_server({'bind_host':'127.0.0.1','bind_port':0},cls.store,tls_context=ctx)
        cls.port=cls.server.server_address[1]
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.client=ssl.create_default_context(cafile=str(cls.store.dir/'https.crt'))
        cls.client.check_hostname=False

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)
        cls.patch.stop();cls.tmp.cleanup()

    def req(self,path,method='GET',host=None,body=None):
        conn=http.client.HTTPSConnection('127.0.0.1',self.port,context=self.client,timeout=5)
        conn.request(method,path,body=body,headers={'Host':host or 'localhost:0'})
        resp=conn.getresponse();data=resp.read();result=(resp.status,data,resp.headers)
        conn.close();return result

    def test_public_static_is_only_login_shell(self):
        status,data,headers=self.req('/console/')
        self.assertEqual(status,200)
        self.assertIn(b'Public local login shell',data)
        self.assertIn("default-src 'none'",headers['Content-Security-Policy'])
        self.assertIn("script-src 'self'",headers['Content-Security-Policy'])
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertIsNone(headers.get('Set-Cookie'))

    def test_js_css_content_types_and_head(self):
        for path,mime in [('/console/assets/index-ABC123.js','text/javascript'),('/console/assets/index-DEF456.css','text/css')]:
            with self.subTest(path=path):
                status,data,headers=self.req(path)
                self.assertEqual(status,200)
                self.assertIn(mime,headers['Content-Type'])
                status2,data2,headers2=self.req(path,'HEAD')
                self.assertEqual(status2,200)
                self.assertEqual(data2,b'')
                self.assertEqual(headers2['Content-Length'],str(len(data)))

    def test_no_private_api_exposure_without_cookie(self):
        for path in ('/api/v1/auth/me','/api/v1/private/capabilities','/api/v1/admin/users'):
            self.assertEqual(self.req(path)[0],401)

    def test_no_source_maps_or_non_whitelisted_files(self):
        for path in ('/console/assets/index-ABC123.js.map','/console/assets/../index.html','/console/assets/secrets.json','/console/admin','/src/main.tsx'):
            self.assertIn(self.req(path)[0],(400,401,404))

    def test_symlinked_js_rejected(self):
        target=self.root/'secret.txt';target.write_text('private marker')
        (self.web/'assets'/'index-SECRET.js').symlink_to(target)
        status,data,_=self.req('/console/assets/index-SECRET.js')
        self.assertEqual(status,404)
        self.assertNotIn(b'private marker',data)

    def test_unusual_methods_rejected(self):
        self.assertEqual(self.req('/console/','POST',body='{}')[0],400)
        self.assertEqual(self.req('/console/','PUT')[0],405)

    def test_invalid_host_rejected(self):
        self.assertEqual(self.req('/console/',host='evil.example')[0],403)

    def test_no_unapproved_files_served(self):
        (self.web/'password.db').write_text('hidden-password')
        self.assertEqual(self.req('/console/password.db')[0],404)

    def test_index_can_be_missing_without_leaking(self):
        (self.web/'index.html').rename(self.web/'index.html.off')
        try:
            status,data,_=self.req('/console/')
            self.assertEqual(status,404)
            self.assertNotIn(b'index.html.off',data)
        finally:
            (self.web/'index.html.off').rename(self.web/'index.html')

if __name__ == '__main__':unittest.main()
