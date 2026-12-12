"""Alpha3-79: regression tests; all package/reboot/workload commands are mocked."""
from contextlib import nullcontext
from copy import deepcopy
import importlib.util
from importlib.machinery import SourceFileLoader
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[3]
ASSETS = ROOT / 'packages/nexus-suite/assets'

def load(path, name):
    loader = SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, path, loader=loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module

m = load(ASSETS / 'nexus-maintenance', 'maintenance_test')
broker = load(ASSETS / 'nexus_setup_broker.py', 'broker_maintenance_test')

SIM = '''Reading package lists... Done
1 upgraded, 1 newly installed, 1 to remove and 0 not upgraded.
Inst example [1:1.0-1] (1:2.0-1 Debian:13/stable [amd64])
Inst sample-data (3.1+dfsg-1 Debian:13/stable [all])
Remv unused [1.0-1]
Conf example (1:2.0-1 Debian:13/stable [amd64])
Conf sample-data (3.1+dfsg-1 Debian:13/stable [all])
'''
EMPTY = '0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n'
HOOK = '''VERSION 3
APT::Architecture=amd64

example 1:1.0-1 amd64 none < 1:2.0-1 amd64 none /var/cache/apt/archives/example.deb
sample-data - - none < 3.1+dfsg-1 all none /var/cache/apt/archives/sample-data.deb
unused 1.0-1 amd64 none > - - none **REMOVE**
example 1:1.0-1 amd64 none < 1:2.0-1 amd64 none **CONFIGURE**
sample-data - - none < 3.1+dfsg-1 all none **CONFIGURE**
'''

def plan(operation='upgrade'):
    rows = m.parse_simulation(SIM, 'amd64')
    for row in rows:
        if row['action']=='remove': row['arch']='amd64'
    return {'source':'nexus_apt_simulation_v2', 'data_simulated':False, 'operation':operation,
            'native':'amd64', 'rows':rows, 'blockers':[], 'plan_id':'A'*32,
            'created_epoch':1000, 'expires_epoch':1300, 'fingerprint':m.fingerprint(operation,'amd64',rows)}

class PlanTests(unittest.TestCase):
    def test_c_locale_plan_preserves_versions_arch_and_all_actions(self):
        p=plan(); self.assertEqual(len(p['rows']),5)
        self.assertIn({'action':'install','package':'example','old':'1:1.0-1','new':'1:2.0-1','arch':'amd64'},p['rows'])
        self.assertEqual(m.parse_simulation(EMPTY,'amd64'),[])

    def test_parser_fails_closed_on_unrecognised_or_foreign_actions(self):
        for text in ('Inst bad', 'Remv foo', 'Purg foo [1.0]', 'Inst foo:i386 (1.2 Debian [i386])',
                     'Conf foo (1.2 Debian [i386])', 'unrecognised output'):
            with self.subTest(text=text), self.assertRaises(m.Refused): m.parse_simulation(text,'amd64')

    def test_removal_metadata_preserves_empty_essential_protected_fields(self):
        row={'action':'remove','package':'unused','old':'1.0','new':None,'arch':None}
        with patch.object(m,'query',return_value='\t\toptional\tamd64'):
            self.assertEqual(m.policy([row],'amd64'),[])
            self.assertEqual(row['arch'],'amd64')

    def test_policy_blocks_nexus_optional_install_protected_removals_and_downgrade(self):
        rows=[{'action':'remove','package':'openssh-server','old':'1','new':None,'arch':None},
              {'action':'remove','package':'essential-test','old':'1','new':None,'arch':None},
              {'action':'install','package':'urbackup-server','old':None,'new':'2','arch':'amd64'},
              {'action':'install','package':'nexus-suite','old':'1','new':'2','arch':'all'},
              {'action':'install','package':'example','old':'2','new':'1','arch':'amd64'}]
        with patch.object(m,'query',side_effect=['\t\toptional\tamd64','yes\t\trequired\tamd64']), \
             patch.object(m.subprocess,'run',return_value=Mock(returncode=1)):
            result=m.policy(rows,'amd64')
        for name in ('openssh-server','essential-test','urbackup-server','nexus-suite','example'):
            self.assertTrue(any(x.startswith(name+':') for x in result))

    def test_hook_requires_exact_review_including_configurations(self):
        m.validate_hook(HOOK,plan())
        for raw in (HOOK.replace('VERSION 3','VERSION 2'), HOOK.replace('1:2.0-1','1:3.0-1',1),
                    HOOK.replace('example 1:1.0-1 amd64 none <','example 1:1.0-1 amd64 none >',1),
                    HOOK + 'extra - - none < 1 amd64 none /tmp/extra.deb\n',
                    HOOK.replace('unused 1.0-1 amd64 none > - - none **REMOVE**\n',''),
                    HOOK.replace('sample-data - - none < 3.1+dfsg-1 all none **CONFIGURE**\n',''),
                    HOOK.replace('amd64 none /var/cache','i386 none /var/cache',1)):
            with self.subTest(raw=raw),self.assertRaises(m.Refused):m.validate_hook(raw,plan())

    def test_foreign_architecture_is_not_silently_accepted(self):
        with patch.object(m,'query',side_effect=['amd64\n','i386\n']), self.assertRaises(m.Refused): m.native_arch()

    def test_workload_unknown_and_active_services_fail_closed(self):
        with patch.object(m,'unit',side_effect=OSError('unavailable')):
            self.assertTrue(m.workloads())
        def unit(name):
            return ('loaded','active','enabled') if name=='urbackupsrv.service' else ('not-found','inactive','')
        with patch.object(m,'unit',side_effect=unit):
            self.assertTrue(any('urbackupsrv' in x for x in m.workloads()))

class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.record=m.empty()
        def read(): return deepcopy(self.record)
        def save(record, **updates):
            record.update(updates); self.record=deepcopy(record)
        self.mocks=[patch.object(m,'read',side_effect=read),patch.object(m,'save',side_effect=save),
                    patch.object(m.time,'time',return_value=1100),patch.object(m,'require_idle'),
                    patch.object(m,'healthy_packages'),patch.object(m,'simulate',return_value=plan()),
                    patch.object(m,'execute'),patch.object(m,'boot_id',return_value='boot-one')]
        self.read,self.save,self.clock,self.idle,self.health,self.sim,self.execute,self.boot=[p.start() for p in self.mocks]
        for p in self.mocks:self.addCleanup(p.stop)
        self.record['plan']=plan()
        self.args={'plan_id':'A'*32,'backup_confirmed':'true'}

    def apply(self): m.perform('system-update-apply',self.args)

    def test_check_refreshes_indexes_not_packages(self):
        m.perform('system-update-check',{})
        self.assertEqual(self.record['checked_epoch'],1100);self.assertEqual(self.record['state'],'completed')
        self.assertEqual(self.execute.call_args.args[-1],'update');self.assertIsNone(self.record['plan'])

    def test_review_only_simulates(self):
        m.perform('system-update-review',{'operation':'upgrade'})
        self.execute.assert_not_called(); self.assertEqual(self.record['plan']['operation'],'upgrade')

    def test_apply_checks_exact_plan_consumes_it_and_never_reboots(self):
        def execute(*argv,**kw):
            self.assertIsNone(self.record['plan']);self.assertEqual(self.record['stage'],'applying')
            self.record['hook_verified']=True
        self.execute.side_effect=execute
        self.apply();self.assertEqual(self.record['state'],'completed');self.assertIsNone(self.record['plan'])
        self.assertEqual(self.record['completed_operation'],'upgrade');self.health.assert_called_once()
        args=self.execute.call_args.args
        self.assertEqual(args[-1],'dist-upgrade');self.assertIn('DPkg::Pre-Install-Pkgs::='+m.GUARD,args)
        self.assertNotIn('reboot',args);self.assertNotIn('autoremove',args)
        self.execute.reset_mock()
        with self.assertRaises(m.Refused):self.apply()
        self.execute.assert_not_called()

    def test_each_operation_has_its_own_fixed_transaction(self):
        for op in ('repair','autoremove'):
            self.record['plan']=plan(op);self.sim.return_value=plan(op)
            self.execute.side_effect=lambda *a,**k:self.record.update(hook_verified=True)
            self.apply(); self.assertEqual(self.execute.call_args.args[-len(m.OPERATIONS[op]):],m.OPERATIONS[op])

    def test_expired_changed_or_blocked_plan_is_consumed_without_mutation(self):
        for key,value in (('expires_epoch',1099),('plan_id','B'*32),('blockers',['protected'])):
            self.record['plan']=plan();self.record['plan'][key]=value
            with self.subTest(key=key), self.assertRaises(m.Refused):self.apply()
            self.assertIsNone(self.record['plan']);self.assertEqual(self.record['state'],'failed')
        self.execute.assert_not_called()

    def test_simulation_drift_requires_fresh_review(self):
        self.sim.return_value={**plan(),'fingerprint':'different'}
        with self.assertRaisesRegex(m.Refused,'transaction_changed'):self.apply()
        self.execute.assert_not_called();self.assertIsNone(self.record['plan'])

    def test_active_backup_or_vm_blocks_apply(self):
        self.idle.side_effect=m.Refused('backup_or_vm_not_quiesced')
        with self.assertRaises(m.Refused):self.apply()
        self.execute.assert_not_called();self.assertEqual(self.record['state'],'failed')

    def test_apt_failure_and_missing_hook_are_not_success(self):
        self.execute.side_effect=subprocess.CalledProcessError(100,['apt-get'])
        with self.assertRaises(subprocess.CalledProcessError):self.apply()
        self.assertEqual(self.record['state'],'failed');self.assertIsNone(self.record['plan'])
        self.record['plan']=plan();self.execute.side_effect=None
        with self.assertRaisesRegex(m.Refused,'apt_hook_not_verified'):self.apply()
        self.assertEqual(self.record['state'],'failed');self.health.assert_not_called()

    def test_reboot_is_separate_and_persisted_before_request(self):
        def execute(*argv,**kw):
            self.assertEqual(self.record['state'],'reboot_pending');self.assertEqual(self.record['boot_before'],'boot-one')
        self.execute.side_effect=execute
        with patch.object(m,'dpkg_reboot_locks',return_value=nullcontext()):
            m.perform('system-reboot',{'backup_confirmed':'true'})
        self.assertEqual(self.execute.call_args.args,('/usr/bin/systemctl','--check-inhibitors=yes','reboot'))
        self.assertEqual(m.reconcile(False)['state'],'reboot_pending')
        self.boot.return_value='boot-two'
        with patch.object(m,'unit',return_value=('loaded','active','enabled')):
            self.assertEqual(m.reconcile(False)['stage'],'recovered')
        self.assertEqual(self.record['state'],'completed')

    def test_reboot_failure_is_visible_not_success(self):
        self.execute.side_effect=subprocess.CalledProcessError(1,['systemctl'])
        with patch.object(m,'dpkg_reboot_locks',return_value=nullcontext()), self.assertRaises(subprocess.CalledProcessError):
            m.perform('system-reboot',{'backup_confirmed':'true'})
        self.assertEqual(self.record['state'],'failed')

    def test_same_boot_timeout_is_unverified(self):
        self.record.update(state='reboot_pending',boot_before='boot-one',started=700)
        self.assertEqual(m.reconcile(False)['stage'],'reboot_unverified')
        self.assertEqual(self.record['state'],'interrupted')

    def test_reboot_recovery_requires_service_and_package_checks(self):
        self.record.update(state='reboot_pending',boot_before='old-boot',started=1050)
        with patch.object(m,'unit',return_value=('loaded','activating','enabled')), patch.object(m,'boot_uptime',return_value=30):
            self.assertEqual(m.reconcile(False)['state'],'reboot_pending')
        self.health.side_effect=m.Refused('dpkg_audit_requires_attention')
        with patch.object(m,'unit',return_value=('loaded','active','enabled')):
            self.assertEqual(m.reconcile(False)['state'],'failed')

    def test_interrupted_job_never_replayed(self):
        self.record.update(state='running',running_plan=plan())
        self.assertEqual(m.reconcile(True)['state'],'running')
        self.assertEqual(m.reconcile(False)['state'],'interrupted');self.assertIsNone(self.record['running_plan'])
        self.execute.assert_not_called()

class BrokerTests(unittest.TestCase):
    def test_owner_confirmation_fields_and_old_combined_apply_rejected(self):
        def req(action,args,confirm):return {'action':action,'arguments':args,'confirm':confirm}
        valid=req('system-update-review',{'operation':'repair'},'REVIEW PACKAGE TRANSACTION')
        self.assertEqual(broker.validate_request(valid),('system-update-review',{'operation':'repair'}))
        self.assertEqual(broker.validate_request(req('maintenance-status',{},'')),('maintenance-status',{}))
        bad=[req('system-update-apply',{'plan_id':'A'*32},'APPLY UPDATES AND REBOOT'),
             req('system-update-apply',{'plan_id':'A'*32,'backup_confirmed':'false'},'APPLY REVIEWED TRANSACTION'),
             req('system-reboot',{},'REBOOT NEXUS SERVER'),
             req('system-update-review',{'operation':'shell'},'REVIEW PACKAGE TRANSACTION'),
             req('system-update-review',{'operation':'upgrade','command':'id'},'REVIEW PACKAGE TRANSACTION')]
        for payload in bad:
            with self.subTest(payload=payload),self.assertRaises(broker.Refused):broker.validate_request(payload)

    def test_pending_reboot_blocks_all_other_setup_mutations(self):
        with tempfile.TemporaryDirectory() as d:
            controller=broker.Controller(Path(d)/'progress.json')
            with patch.object(broker.maintenance,'JOURNAL',Path(d)/'progress.json'), \
                 patch.object(broker.maintenance,'reconcile',return_value={'state':'reboot_pending'}), \
                 patch.object(broker.threading,'Thread') as thread:
                (Path(d)/'progress.json').touch()
                self.assertFalse(controller.submit('vm-start',{'uuid':'x'})['ok']);thread.assert_not_called()
                self.assertFalse(controller.submit('system-update-check',{})['ok'])

    def test_broker_serializes_maintenance_and_existing_setup_actions(self):
        with tempfile.TemporaryDirectory() as d:
            controller=broker.Controller(Path(d)/'progress.json')
            with patch.object(broker.maintenance,'reconcile',return_value={'state':'idle'}), \
                 patch.object(broker.threading,'Thread') as thread:
                self.assertTrue(controller.submit('system-update-check',{})['ok'])
                self.assertFalse(controller.submit('vm-host-install',{})['ok'])
                thread.return_value.start.assert_called_once()

    @unittest.skipUnless(os.geteuid()==0,'root-owned journal filesystem acceptance')
    def test_actual_root_private_journal_and_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as d,patch.object(m,'STATE',Path(d)),patch.object(m,'JOURNAL',Path(d)/'maintenance.json'):
            record=m.empty();m.save(record,state='reboot_pending',boot_before='old-boot')
            self.assertEqual(m.read()['state'],'reboot_pending');self.assertEqual(m.JOURNAL.stat().st_mode&0o777,0o600)
            m.JOURNAL.unlink();m.JOURNAL.symlink_to('/dev/null')
            with self.assertRaises((OSError,m.Refused)):m.read()

if __name__=='__main__':unittest.main()
