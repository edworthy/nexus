import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {api,type UrBackupClientsReply,type UrBackupFileVersionsReply} from '../src/api';
import BackupVersionList from '../src/BackupVersionList';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const now=()=>Math.floor(Date.now()/1000);
const client=(id=31,name='DebianLab')=>({id,name,online:false}) as UrBackupClientsReply['clients'][number];
const snapshot=():UrBackupFileVersionsReply=>({
 api_version:'v1',source:'urbackup_authenticated_backups_api',
 scope:'one_selected_client_file_version_metadata',
 data_simulated:false,authenticated:true,
 client_id:31,client_name:'DebianLab',observed_epoch:now(),
 file_versions:[
  {backup_id:103,backuptime_epoch:now()-200,kind:'incremental_file',
   size_bytes:1024,archived:false,delete_pending:false},
  {backup_id:102,backuptime_epoch:now()-500,kind:'full_file',
   size_bytes:0,archived:false,delete_pending:true},
 ],
 returned_count:2,provider_record_count:2,limited_to_recent_50:false,
 file_contents_included:false,credentials_stored:false,
 backup_integrity_verified:false,download_available_verified:false,
 restore_verified:false,privileged_actions:false,
 note:'read-only provider metadata',
});

function submit(){
 fireEvent.change(screen.getByLabelText('UrBackup version-reader account'),
   {target:{value:'reader'}});
 fireEvent.change(screen.getByLabelText('Version-reader password (one-time)'),
   {target:{value:'temporary-secret'}});
 fireEvent.click(screen.getByRole('button',{name:'Read backup versions'}));
}
describe('Alpha3-57 file version browser',()=>{
 it('requires explicit credentials and displays only provider metadata',async()=>{
   const search=vi.spyOn(api,'urbackupFileVersions').mockResolvedValue(snapshot());
   const selected=vi.fn();
   render(<BackupVersionList client={client()} csrf="csrf-test"
      serviceObserved={true} onSelectVersion={selected}/>);
   const button=screen.getByRole('button',{name:'Read backup versions'}) as HTMLButtonElement;
   expect(button.disabled).toBe(true);
   submit();
   const results=await screen.findByRole('region',{name:'Observed file backup versions'});
   expect(search).toHaveBeenCalledWith('csrf-test','reader','temporary-secret',31,'DebianLab');
   expect((screen.getByLabelText('Version-reader password (one-time)') as HTMLInputElement).value)
     .toBe('');
   expect(within(results).getByText('Backup 103')).toBeTruthy();
   expect(within(results).getByText('Backup 102')).toBeTruthy();
   const choose=within(results).getAllByRole('button',{name:'Select version'});
   expect((choose[1] as HTMLButtonElement).disabled).toBe(true);
   fireEvent.click(choose[0]);
   expect(selected).toHaveBeenCalledWith(expect.objectContaining({backup_id:103,kind:'incremental_file'}));
   expect(within(results).getByText(/Selected UrBackup backup ID 103/)).toBeTruthy();
   expect(within(results).getByText(/This selection does not start a restore/)).toBeTruthy();
 });

 it('rejects mismatched provider client instead of fabricating an empty list',async()=>{
   vi.spyOn(api,'urbackupFileVersions').mockResolvedValue({
     ...snapshot(),client_name:'DifferentDevice'
   } as UrBackupFileVersionsReply);
   render(<BackupVersionList client={client()} csrf="csrf-test"
      serviceObserved={true} onSelectVersion={vi.fn()}/>);
   submit();
   expect(await screen.findByRole('alert')).toBeTruthy();
   expect(screen.queryByRole('region',{name:'Observed file backup versions'})).toBeNull();
 });

 it('never queries versions without selected computer and verified server',()=>{
   const search=vi.spyOn(api,'urbackupFileVersions');
   const {rerender}=render(<BackupVersionList client={null} csrf="csrf-test"
      serviceObserved={true} onSelectVersion={vi.fn()}/>);
   expect((screen.getByRole('button',{name:'Read backup versions'}) as HTMLButtonElement).disabled).toBe(true);
   rerender(<BackupVersionList client={client()} csrf="csrf-test"
      serviceObserved={false} onSelectVersion={vi.fn()}/>);
   expect((screen.getByRole('button',{name:'Read backup versions'}) as HTMLButtonElement).disabled).toBe(true);
   expect(search).not.toHaveBeenCalled();
 });

 it('clears observed versions when the selected client changes',async()=>{
   vi.spyOn(api,'urbackupFileVersions').mockResolvedValue(snapshot());
   const handle=vi.fn();
   const {rerender}=render(<BackupVersionList client={client()} csrf="csrf-test"
      serviceObserved={true} onSelectVersion={handle}/>);
   submit();
   expect(await screen.findByRole('region',{name:'Observed file backup versions'})).toBeTruthy();
   rerender(<BackupVersionList client={client(32,'Other')} csrf="csrf-test"
      serviceObserved={true} onSelectVersion={handle}/>);
   await waitFor(()=>expect(screen.queryByRole('region',{name:'Observed file backup versions'})).toBeNull());
   expect((screen.getByLabelText('Version-reader password (one-time)') as HTMLInputElement).value).toBe('');
 });
});
