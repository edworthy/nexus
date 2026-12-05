import { describe, expect, it } from 'vitest';
import { buildRecoveryEvidence } from '../src/recoveryEvidence';
import type { UrBackupFileHistoryReply, UrBackupClientsReply } from '../src/api';
import type { RestoreComparison } from '../src/restoreComparison';

const now=1796500000;
const client:UrBackupClientsReply['clients'][number]={
  id:17,name:'Windows Test',online:true,last_file_backup_epoch:now-100,
  last_image_backup_epoch:null,file_status:'reported_ok',image_status:'unknown'
};
const history:UrBackupFileHistoryReply={
  api_version:'v1',source:'urbackup_status_and_lastacts',
  scope:'selected_client_recent_file_activity_only',data_simulated:false,
  client_id:17,client_name:'Windows Test',observed_epoch:now-100,
  client_online:true,last_file_backup_epoch:now-150,last_file_status:'reported_ok',
  last_file_issue_count:0,activity_window_limited:true,
  recent_file_records:[{record_id:41,kind:'full_file',size_bytes:1024,
    duration_seconds:40,result:'provider_recorded',restore_verified:false}],
  warning_codes:[],backup_integrity_verified:false,restore_verified:false,
  credentials_stored:false,note:'Provider metadata only'
};
const comparison:RestoreComparison={
  state:'matching_bytes',sourceSha256:'a'.repeat(64),restoredSha256:'a'.repeat(64),
  bytes:1024,localBytesCompared:true,backupProvenanceVerified:false,serverChanges:false
};
const assess=(c:typeof client|null=client,h:UrBackupFileHistoryReply|null=history,
  cmp:RestoreComparison|null=comparison,id:number|null=41,source=true,dest=true,time=now)=>
  buildRecoveryEvidence(c,h,cmp,id,source,dest,time);

describe('B013 local recovery review evidence',()=>{
  it('never asserts independently verified backups even with all manual evidence',()=>{
    const result=assess();
    expect(result.review_state).toBe('manual_review_ready');
    expect(result.comparison).toBe('bytes_match');
    expect(result.selected_file_record_id).toBe(41);
    expect(result.operator_confirms_backup_source).toBe(true);
    expect(result.operator_confirms_separate_destination).toBe(true);
    expect(result.backup_integrity_verified).toBe(false);
    expect(result.restore_verified).toBe(false);
    expect(result.credentials_included).toBe(false);
    expect(JSON.stringify(result)).not.toContain('password');
  });
  it('requires selected client and a matching provider history identity',()=>{
    expect(assess(null).review_state).toBe('choose_client');
    expect(assess(client,null).review_state).toBe('history_missing');
    expect(assess(client,{...history,client_id:18}).review_state).toBe('history_missing');
    expect(assess(client,{...history,client_name:'Other'}).review_state).toBe('history_missing');
  });
  it('rejects stale or implausible provider snapshots',()=>{
    expect(assess(client,{...history,observed_epoch:now-3600}).review_state).toBe('history_stale');
    expect(assess(client,{...history,observed_epoch:now+3600}).review_state).toBe('history_stale');
  });
  it('requires a good provider result, no critical warnings and a chosen record',()=>{
    expect(assess(client,{...history,last_file_status:'reported_not_ok'}).review_state).toBe('provider_warning');
    expect(assess(client,{...history,warning_codes:['provider_issues_nonzero']}).review_state).toBe('provider_warning');
    expect(assess(client,{...history,warning_codes:['client_offline']}).review_state).toBe('provider_warning');
    expect(assess(client,history,comparison,null).review_state).toBe('record_missing');
    expect(assess(client,history,comparison,999).review_state).toBe('record_missing');
  });
  it('rejects mismatched, untrusted or missing file comparisons',()=>{
    expect(assess(client,history,null).review_state).toBe('comparison_missing');
    expect(assess(client,history,{...comparison,state:'different_bytes'}).review_state).toBe('bytes_differ');
    expect(assess(client,history,{...comparison,restoredSha256:'b'.repeat(64)}).review_state).toBe('bytes_differ');
    expect(assess(client,history,{...comparison,localBytesCompared:false}).review_state).toBe('bytes_differ');
  });
  it('requires both explicit operator confirmations',()=>{
    expect(assess(client,history,comparison,41,false,true).review_state).toBe('operator_confirmation_missing');
    expect(assess(client,history,comparison,41,true,false).review_state).toBe('operator_confirmation_missing');
  });
  it('never includes provider raw activity details or secrets',()=>{
    const result=assess();
    const serialized=JSON.stringify(result);
    expect(serialized).not.toContain('private path');
    expect(serialized).not.toContain('client key');
    expect(serialized).not.toContain('session');
    expect(result.source).toBe('nexus_local_manual_recovery_review');
    expect(result.evidence_collected_locally).toBe(true);
  });
});
