import {describe,expect,it} from 'vitest';
import {assessBackupNowObservation} from '../src/backupNow';
import type {UrBackupFileProgressReply,UrBackupFileHistoryReply} from '../src/api';
const observed=1796561700;
const progress=(actions:UrBackupFileProgressReply['actions']):UrBackupFileProgressReply=>({
 api_version:'v1',source:'urbackup_authenticated_progress_api',
 scope:'selected_client_file_actions_only',data_simulated:false,
 client_id:31,client_name:'DebianLab',observed_epoch:observed,
 progress_state:actions.length?'active_file_actions':'none_reported',
 actions,backup_completed:false,restore_verified:false,credentials_stored:false,
 note:'provider snapshot only'
});
const history=(ts:number,good=true):UrBackupFileHistoryReply=>({
 api_version:'v1',source:'urbackup_status_and_lastacts',
 scope:'selected_client_recent_file_activity_only',data_simulated:false,
 client_id:31,client_name:'DebianLab',observed_epoch:observed,
 client_online:true,last_file_backup_epoch:ts,
 last_file_status:good?'reported_ok':'reported_not_ok',
 last_file_issue_count:good?0:2,
 activity_window_limited:true,recent_file_records:[],warning_codes:[],
 backup_integrity_verified:false,restore_verified:false,
 credentials_stored:false,note:'provider status only'
});
describe('Alpha3-55 truthful Backup Now monitoring',()=>{
 it('never claims completion for 100% or a missing active action',()=>{
   const full=assessBackupNowObservation(31,'DebianLab',observed-100,observed,
     progress([{action_id:7,kind:'full_file',percent:100}]));
   expect(full.state).toBe('active_reported');
   expect(full.percent).toBe(100);
   expect(full.independentlyVerified).toBe(false);
   expect(full.restoreVerified).toBe(false);
   const gone=assessBackupNowObservation(31,'DebianLab',observed-100,observed,progress([]));
   expect(gone.state).toBe('no_action_reported');
 });
 it('reports provider recent file backup only with same-client fresh status and no issues',()=>{
   const good=assessBackupNowObservation(31,'DebianLab',observed-120,observed,
     progress([]),history(observed-20));
   expect(good.state).toBe('provider_recent_record');
   expect(good.independentlyVerified).toBe(false);
   const warning=assessBackupNowObservation(31,'DebianLab',observed-120,observed,
     progress([]),history(observed-20,false));
   expect(warning.state).toBe('provider_problem');
   expect(assessBackupNowObservation(31,'DebianLab',observed-50,observed,
     progress([]),history(observed-900)).state).toBe('no_action_reported');
 });
 it('fails closed on wrong client, stale timestamps or simulated provider data',()=>{
   expect(assessBackupNowObservation(31,'DebianLab',observed-100,observed,
     {...progress([]),client_id:99}).state).toBe('unavailable');
   expect(assessBackupNowObservation(31,'DebianLab',observed-100,observed,
     {...progress([]),observed_epoch:observed-500}).state).toBe('unavailable');
   expect(assessBackupNowObservation(31,'DebianLab',observed-100,observed,
     {...progress([]),data_simulated:true} as unknown as UrBackupFileProgressReply).state).toBe('unavailable');
   expect(assessBackupNowObservation(31,'DebianLab',observed-100,observed,
     progress([]),{...history(observed-20),client_name:'Other'}).state).toBe('unavailable');
 });
 it('reports unknown progress correctly when UrBackup supplies null',()=>{
   const result=assessBackupNowObservation(31,'DebianLab',observed-10,observed,
     progress([{action_id:9,kind:'incremental_file',percent:null}]));
   expect(result.state).toBe('active_reported');
   expect(result.percent).toBeNull();
 });
});
