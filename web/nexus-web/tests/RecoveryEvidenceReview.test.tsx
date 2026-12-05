import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import RecoveryEvidenceReview from '../src/RecoveryEvidenceReview';
import type { UrBackupFileHistoryReply, UrBackupClientsReply } from '../src/api';
import type { RestoreComparison } from '../src/restoreComparison';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const now=Math.floor(Date.now()/1000);
const client:UrBackupClientsReply['clients'][number]={
  id:17,name:'Disposable Windows PC',online:true,last_file_backup_epoch:now-150,
  last_image_backup_epoch:null,file_status:'reported_ok',image_status:'unknown',
};
const history:UrBackupFileHistoryReply={
  api_version:'v1',source:'urbackup_status_and_lastacts',
  scope:'selected_client_recent_file_activity_only',data_simulated:false,
  client_id:17,client_name:client.name,observed_epoch:now,
  client_online:true,last_file_backup_epoch:now-150,last_file_status:'reported_ok',
  last_file_issue_count:0,activity_window_limited:true,
  recent_file_records:[{record_id:41,kind:'full_file',size_bytes:15,
    duration_seconds:10,result:'provider_recorded',restore_verified:false}],
  warning_codes:[],backup_integrity_verified:false,restore_verified:false,
  credentials_stored:false,note:'Only provider data',
};
const comparison:RestoreComparison={
  state:'matching_bytes',sourceSha256:'a'.repeat(64),restoredSha256:'a'.repeat(64),
  bytes:15,localBytesCompared:true,backupProvenanceVerified:false,serverChanges:false,
};

describe('Manual recovery evidence review',()=>{
  it('needs a matching provider record, byte comparison and both attestations',()=>{
    render(<RecoveryEvidenceReview client={client} history={history} comparison={comparison}/>);
    expect(screen.getByText('Review status: record missing')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Provider file-backup record used for this test'),
      {target:{value:'41'}});
    expect(screen.getByText('Review status: operator confirmation missing')).toBeTruthy();
    fireEvent.click(screen.getByLabelText(/I manually confirmed that I restored/));
    fireEvent.click(screen.getByLabelText(/I restored into a separate folder/));
    expect(screen.getByText('Review status: manual review ready')).toBeTruthy();
    expect(screen.getByText(/never sets/)).toBeTruthy();
  });
  it('resets record selection and attestations on a new client',()=>{
    const rendered=render(<RecoveryEvidenceReview client={client} history={history} comparison={comparison}/>);
    fireEvent.change(screen.getByLabelText('Provider file-backup record used for this test'),
      {target:{value:'41'}});
    fireEvent.click(screen.getByLabelText(/I manually confirmed that I restored/));
    rendered.rerender(<RecoveryEvidenceReview client={{...client,id:18,name:'Another PC'}}
      history={null} comparison={null}/>);
    expect((screen.getByLabelText('Provider file-backup record used for this test') as HTMLSelectElement).value).toBe('');
    expect((screen.getByLabelText(/I manually confirmed that I restored/) as HTMLInputElement).checked).toBe(false);
    expect(screen.getByText('Review status: history missing')).toBeTruthy();
  });
  it('copies only non-certifying evidence when operator explicitly chooses to',async()=>{
    const clipboard=vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(window.navigator,'clipboard',{
      configurable:true,value:{writeText:clipboard}
    });
    render(<RecoveryEvidenceReview client={client} history={history} comparison={comparison}/>);
    fireEvent.change(screen.getByLabelText('Provider file-backup record used for this test'),
      {target:{value:'41'}});
    fireEvent.click(screen.getByLabelText(/I manually confirmed that I restored/));
    fireEvent.click(screen.getByLabelText(/I restored into a separate folder/));
    fireEvent.click(screen.getByRole('button',{name:'Copy local evidence summary (JSON)'}));
    await waitFor(()=>expect(clipboard).toHaveBeenCalledTimes(1));
    const copied=JSON.parse(clipboard.mock.calls[0][0]);
    expect(copied.review_state).toBe('manual_review_ready');
    expect(copied.credentials_included).toBe(false);
    expect(copied.restore_verified).toBe(false);
    expect(copied.backup_integrity_verified).toBe(false);
    expect(copied.selected_file_record_id).toBe(41);
  });
});
