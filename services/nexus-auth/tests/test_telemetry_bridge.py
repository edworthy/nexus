"""B008: authenticated, fixed-loopback metrics proxy and owner-only support bundle."""
import http.client
import importlib.util
import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nexus_auth_bridge_test', ROOT / 'src/nexus_auth.py')
auth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auth)

DATA = {'api_version':'v1','source':'linux_kernel_read_only','scope':'nexus_host_only',
        'sampled_at':'2026-12-02T20:00:00+00:00','data_simulated':False,
        'cpu':{'status':'warming_up','usage_percent':None},'temperatures':{'status':'unavailable','readings':[]}}
DIAGNOSTICS = {'format':'nexus-redacted-support-bundle-v1','contains_secrets':False,
               'contains_network_identifiers':False, 'telemetry':DATA}


class AuthenticatedMetrics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state = Path(cls.tmp.name)
        cls.store = auth.Store(cls.state)
        cls.context=auth._certificate(cls.state)
        cls.server = auth.make_server({'bind_host':'127.0.0.1','bind_port':0},cls.store,tls_context=cls.context)
        cls.port=cls.server.server_address[1]
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.ssl=ssl.create_default_context(cafile=str(cls.state/'https.crt'))
        secret=json.loads((cls.state/'bootstrap.token').read_text())['token']
        status,_,headers=cls.req('POST','/api/v1/auth/enroll',{'username':'OwnerUser','password':'owner-password-nexus-2026','bootstrap':secret})
        assert status==201
        cls.owner=headers['Set-Cookie'].split(';',1)[0]
        cls.store.add_viewer('ViewerUser','viewer-password-nexus-2026')
        status,_,headers=cls.req('POST','/api/v1/auth/login',{'username':'ViewerUser','password':'viewer-password-nexus-2026'})
        assert status==200
        cls.viewer=headers['Set-Cookie'].split(';',1)[0]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3);cls.tmp.cleanup()

    @classmethod
    def req(cls,method,path,body=None,session=None,host='localhost:0'):
        c=http.client.HTTPSConnection('127.0.0.1',cls.port,context=cls.ssl,timeout=3)
        headers={'Host':host}
        if session:headers['Cookie']=session
        body_data=json.dumps(body).encode() if body is not None else None
        if body_data is not None:headers['Content-Type']='application/json'
        c.request(method,path,body=body_data,headers=headers)
        response=c.getresponse();contents=response.read();result=(response.status,json.loads(contents) if contents else None,response.headers)
        c.close();return result

    def test_no_anonymous_telemetry_or_report(self):
        for path in ('/api/v1/private/metrics','/api/v1/private/diagnostics'):
            with self.subTest(path=path):
                self.assertEqual(self.req('GET',path)[0],401)

    def test_owner_and_viewer_read_only_metrics(self):
        with mock.patch.object(auth,'core_telemetry',return_value=DATA) as backend:
            for session in (self.owner,self.viewer):
                status,data,h=self.req('GET','/api/v1/private/metrics',session=session)
                self.assertEqual(status,200)
                self.assertEqual(data,DATA)
                self.assertEqual(h['Cache-Control'],'no-store')
                self.assertIsNone(h.get('Access-Control-Allow-Origin'))
            self.assertEqual(backend.call_args_list,[mock.call('/api/v1/metrics')]*2)

    def test_only_owner_can_download_diagnostics(self):
        with mock.patch.object(auth,'core_telemetry',return_value=DIAGNOSTICS) as backend:
            self.assertEqual(self.req('GET','/api/v1/private/diagnostics',session=self.viewer)[0],403)
            self.assertEqual(self.req('GET','/api/v1/private/diagnostics',session=self.owner)[0],200)
            backend.assert_called_once_with('/api/v1/diagnostics')

    def test_failed_core_is_503_not_fake_zero(self):
        with mock.patch.object(auth,'core_telemetry',return_value=None):
            status,data,_=self.req('GET','/api/v1/private/metrics',session=self.owner)
            self.assertEqual(status,503)
            self.assertEqual(data['error'],'metrics_unavailable')

    def test_no_telemetry_writes_or_unlisted_routes(self):
        self.assertEqual(self.req('POST','/api/v1/private/metrics',{},session=self.owner)[0],403)  # CSRF before route and no write proxy
        self.assertEqual(self.req('GET','/api/v1/private/metrics?target=evil',session=self.owner)[0],400)
        self.assertEqual(self.req('GET','/api/v1/private/metrics',session=self.owner,host='evil.com')[0],403)
        self.assertEqual(self.req('GET','/api/v1/private/metrics/admin',session=self.owner)[0],404)

    def test_fixed_upstream_never_forwards_arbitrary_path(self):
        with self.assertRaises(ValueError):auth.core_telemetry('http://evil.example/')
        with self.assertRaises(ValueError):auth.core_telemetry('/api/v1/admin/users')

    def test_validates_core_metrics_contract(self):
        response=mock.MagicMock()
        response.status=200
        response.read.return_value=json.dumps({**DATA,'data_simulated':True}).encode()
        response.getheader.return_value='application/json'
        connection=mock.MagicMock()
        connection.getresponse.return_value=response
        with mock.patch.object(auth.http.client,'HTTPConnection',return_value=connection):
            self.assertIsNone(auth.core_telemetry('/api/v1/metrics'))
            connection.request.assert_called_once_with('GET','/api/v1/metrics',headers={'Host':'127.0.0.1:8767'})

    def test_observed_details_survive_the_existing_proxy(self):
        sample={**DATA,'cpu_threads':{'status':'available','truncated':False,'frequency_source':'scaling_cur_freq',
            'threads':[{'cpu':0,'status':'available','usage_percent':0.0,'scaling_khz':800000,'governor':'powersave','driver':'amd-pstate'}]},
            'graphics':[{'device':'card0','driver':'amdgpu','sensors':{'reported_soc_power_w':7.5}}]}
        response=mock.MagicMock();response.status=200
        response.read.return_value=json.dumps(sample).encode();response.getheader.return_value='application/json'
        connection=mock.MagicMock();connection.getresponse.return_value=response
        with mock.patch.object(auth.http.client,'HTTPConnection',return_value=connection):
            self.assertEqual(auth.core_telemetry('/api/v1/metrics'),sample)


if __name__=='__main__':unittest.main()
