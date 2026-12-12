"""Real HTTPS/Auth boundary against a mocked privileged broker; no host changes."""
import importlib.util
import http.client
import json
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[3]

class MaintenanceAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('maintenance_auth_test',ROOT/'services/nexus-auth/src/nexus_auth.py')
        cls.auth=importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.auth)
        cls.temp=tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.temp.cleanup)
        folder=Path(cls.temp.name)
        cls.store=cls.auth.Store(folder/'auth')
        cls.password='test owner password 123456'
        bootstrap=json.loads((cls.store.dir/'bootstrap.token').read_text())['token']
        cls.owner_cookie,cls.owner_csrf=cls.store.enroll('owneruser',cls.password,bootstrap)
        cls.viewer_password='test viewer password 123456'
        cls.store.add_viewer('vieweruser',cls.viewer_password)
        cls.viewer_cookie,cls.viewer_csrf=cls.store.login('vieweruser',cls.viewer_password)
        key=folder/'key.pem'; cert=folder/'cert.pem'
        subprocess.run(['/usr/bin/openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-sha256',
                        '-keyout',str(key),'-out',str(cert),'-subj','/CN=localhost',
                        '-addext','subjectAltName=DNS:localhost,IP:127.0.0.1'],check=True,capture_output=True,timeout=30)
        server_tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server_tls.load_cert_chain(cert,key)
        cls.client_tls=ssl.create_default_context(cafile=str(cert))
        cls.server=cls.auth.make_server({'bind_host':'127.0.0.1','bind_port':0},cls.store,tls_context=server_tls)
        cls.worker=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.worker.start()
        cls.addClassCleanup(cls.close_server)
    @classmethod
    def close_server(cls):
        cls.server.shutdown();cls.server.server_close();cls.worker.join(5)
    def request(self,path,method='GET',cookie=None,csrf=None,body=None,origin='https://127.0.0.1:0'):
        headers={'Host':'127.0.0.1:0'}
        if origin is not None:headers['Origin']=origin
        if cookie:headers['Cookie']=self.auth.COOKIE_NAME+'='+cookie
        if csrf:headers['X-CSRF-Token']=csrf
        if body is not None:headers['Content-Type']='application/json'
        c=http.client.HTTPSConnection('127.0.0.1',self.server.server_port,context=self.client_tls,timeout=5)
        try:
            c.request(method,path,None if body is None else json.dumps(body),headers)
            r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()
    def body(self):
        return {'action':'system-update-review','arguments':{'operation':'upgrade'},
                'confirm':'REVIEW PACKAGE TRANSACTION','current_password':self.password}
    def test_maintenance_status_requires_owner(self):
        route='/api/v1/admin/maintenance/status'
        with patch.object(self.auth,'broker_request',return_value={'ok':True,'maintenance':{'version':2}}) as request:
            self.assertEqual(self.request(route)[0],401)
            self.assertEqual(self.request(route,cookie=self.viewer_cookie)[0],403)
            request.assert_not_called()
            self.assertEqual(self.request(route,cookie=self.owner_cookie)[0],200)
            request.assert_called_once_with({'action':'maintenance-status','arguments':{},'confirm':''})
    def test_action_rejects_viewer_missing_csrf_and_wrong_origin(self):
        route='/api/v1/admin/setup/action'
        with patch.object(self.auth,'broker_request') as broker:
            self.assertEqual(self.request(route,'POST',self.viewer_cookie,self.viewer_csrf,self.body())[0],403)
            self.assertEqual(self.request(route,'POST',self.owner_cookie,None,self.body())[0],403)
            self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,self.body(),origin='https://other.test')[0],403)
            self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,self.body(),origin=None)[0],403)
            broker.assert_not_called()
    def test_review_requires_owner_password_and_forwards_no_credentials(self):
        route='/api/v1/admin/setup/action'
        with patch.object(self.auth,'broker_request',return_value={'ok':True,'job':{'state':'running'}}) as broker:
            body=self.body();body['current_password']='incorrect password'
            self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,body)[0],403)
            broker.assert_not_called()
            self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,self.body())[0],202)
            broker.assert_called_once_with({'action':'system-update-review','arguments':{'operation':'upgrade'},'confirm':'REVIEW PACKAGE TRANSACTION'})
    def test_reboot_and_apply_allow_existing_owner_session(self):
        route='/api/v1/admin/setup/action'
        with patch.object(self.auth,'broker_request',return_value={'ok':True,'job':{'state':'running'}}) as broker:
            for action,fields,phrase in [('system-update-apply',{'plan_id':'A'*32,'backup_confirmed':'true'},'APPLY REVIEWED TRANSACTION'),('system-reboot',{'backup_confirmed':'true'},'REBOOT NEXUS SERVER')]:
                body={'action':action,'arguments':fields,'confirm':phrase,'current_password':''}
                self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,body)[0],202)
                self.assertEqual(broker.call_args.args[0],{'action':action,'arguments':fields,'confirm':phrase})

    def test_session_action_without_password(self):
        route='/api/v1/admin/setup/action'
        with patch.object(self.auth,'broker_request',return_value={'ok':True,'job':{'state':'running'}}) as broker:
            body=self.body();body['current_password']=''
            self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,body)[0],202)
            broker.assert_called_once_with({'action':'system-update-review','arguments':{'operation':'upgrade'},'confirm':'REVIEW PACKAGE TRANSACTION'})
            broker.reset_mock()
            self.assertEqual(self.request(route,'POST',self.viewer_cookie,self.viewer_csrf,body)[0],403)
            self.assertEqual(self.request(route,'POST',self.owner_cookie,None,body)[0],403)
            self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,body,origin='https://other.test')[0],403)
            self.assertEqual(self.request(route,'POST','expired-session',self.owner_csrf,body)[0],401)
            broker.assert_not_called()

    def test_sensitive_actions_still_require_password(self):
        route='/api/v1/admin/setup/action'
        with patch.object(self.auth,'broker_request') as broker:
            for action in ('storage-format-arm','storage-format-commit','cloudflare-hostname','rdp-enable','gnome-rdp-prepare'):
                body={'action':action,'arguments':{},'confirm':action.upper(),'current_password':''}
                self.assertEqual(self.request(route,'POST',self.owner_cookie,self.owner_csrf,body)[0],403)
            broker.assert_not_called()

if __name__=='__main__':unittest.main()
