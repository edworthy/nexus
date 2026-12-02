"""B009: fixed, session-protected network endpoints never expose traffic metadata."""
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
spec = importlib.util.spec_from_file_location('nexus_auth_network_test', ROOT/'src/nexus_auth.py')
auth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auth)

LIVE = {'api_version':'v1','source':'linux_proc_net_dev','scope':'nexus_host_interfaces_only',
        'data_simulated':False,'sampled_at':'2026-12-02T20:30:00+00:00','status':'warming_up',
        'physical_totals':{'status':'warming_up','rx_mbps':None,'tx_mbps':None},
        'interfaces':[],'web_destinations':'not_collected','client_attribution':'not_available_without_gateway'}
HISTORY = {'api_version':'v1','source':'linux_proc_net_dev','scope':'nexus_host_interfaces_only',
           'data_simulated':False,'period':'24h','status':'collecting','resolution_seconds':300,
           'points':[],'aggregate':'physical_nics_only'}


class HTTPSNetwork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.state=Path(cls.tmp.name)
        cls.store=auth.Store(cls.state)
        ctx=auth._certificate(cls.state)
        cls.server=auth.make_server({'bind_host':'127.0.0.1','bind_port':0},cls.store,tls_context=ctx)
        cls.port=cls.server.server_address[1]
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.ssl=ssl.create_default_context(cafile=str(cls.state/'https.crt'))
        token=json.loads((cls.state/'bootstrap.token').read_text())['token']
        status,_,headers=cls.req('POST','/api/v1/auth/enroll',{'username':'Owner001','password':'owner-password-nexus-2026','bootstrap':token})
        assert status==201
        cls.owner=headers['Set-Cookie'].split(';',1)[0]
        cls.store.add_viewer('Viewer001','viewer-password-nexus-2026')
        status,_,headers=cls.req('POST','/api/v1/auth/login',{'username':'Viewer001','password':'viewer-password-nexus-2026'})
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
        data=json.dumps(body).encode() if body is not None else None
        if data is not None:headers['Content-Type']='application/json'
        c.request(method,path,body=data,headers=headers)
        resp=c.getresponse();payload=resp.read()
        result=(resp.status,json.loads(payload) if payload else None,resp.headers)
        c.close();return result

    def test_no_anonymous_network_reading(self):
        for path in ('/api/v1/private/network/live','/api/v1/private/network/history/24h','/api/v1/private/network/history/7d'):
            self.assertEqual(self.req('GET',path)[0],401)

    def test_owner_and_viewer_may_read_host_only_live_rates(self):
        with mock.patch.object(auth,'core_network',return_value=LIVE) as backend:
            for session in (self.owner,self.viewer):
                code,data,h=self.req('GET','/api/v1/private/network/live',session=session)
                self.assertEqual(code,200);self.assertEqual(data,LIVE)
                self.assertEqual(h['Cache-Control'],'no-store')
                self.assertIsNone(h.get('Access-Control-Allow-Origin'))
            self.assertEqual(backend.call_args_list,[mock.call('/api/v1/network/live')]*2)

    def test_only_fixed_windows_supported(self):
        with mock.patch.object(auth,'core_network',return_value=HISTORY) as backend:
            for p in ('24h','7d'):
                self.assertEqual(self.req('GET','/api/v1/private/network/history/'+p,session=self.viewer)[0],200)
            self.assertEqual(backend.call_args_list,[mock.call('/api/v1/network/history/24h'),
                                                      mock.call('/api/v1/network/history/7d')])

    def test_writes_and_dynamic_queries_rejected(self):
        self.assertEqual(self.req('POST','/api/v1/private/network/live',{},session=self.owner)[0],403)
        self.assertEqual(self.req('GET','/api/v1/private/network/live?interface=/etc/passwd',session=self.owner)[0],400)
        self.assertEqual(self.req('GET','/api/v1/private/network/history/30d',session=self.owner)[0],404)
        self.assertEqual(self.req('GET','/api/v1/private/network/live',session=self.owner,host='evil.local')[0],403)

    def test_no_fabricated_data_when_core_fails(self):
        with mock.patch.object(auth,'core_network',return_value=None):
            code,data,_=self.req('GET','/api/v1/private/network/live',session=self.owner)
            self.assertEqual(code,503)
            self.assertEqual(data['error'],'network_unavailable')

    def test_proxy_rejects_untrusted_network_contract(self):
        for violation in ({**LIVE,'source':'mock'},{**LIVE,'data_simulated':True},{**LIVE,'scope':'all_lan'}):
            response=mock.MagicMock()
            response.status=200;response.read.return_value=json.dumps(violation).encode();response.getheader.return_value='application/json'
            connection=mock.MagicMock();connection.getresponse.return_value=response
            with mock.patch.object(auth.http.client,'HTTPConnection',return_value=connection):
                self.assertIsNone(auth.core_network('/api/v1/network/live'))

    def test_no_arbitrary_upstream_path_or_url(self):
        for path in ('http://example.com','/api/v1/network/history/1y','/api/v1/shell'):
            with self.assertRaises(ValueError):auth.core_network(path)


if __name__=='__main__':unittest.main()
