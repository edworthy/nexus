import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import BackupManagementPanel from '../src/BackupManagementPanel';
import {api,type UrBackupManagementInspection,type UrBackupManagementSaved,
  type UrBackupClientsReply,type UrBackupStatus} from '../src/api';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const now=()=>Math.floor(Date.now()/1000);
const client={id:31,name:'DebianLab',online:true} as UrBackupClientsReply['clients'][number];
const server={package_status:'installed',service_status:'active',
  local_web_port:{status:'reachable_unverified'}} as UrBackupStatus;
const reviewed=():UrBackupManagementInspection=>({
  api_version:'v1',source:'urbackup_selected_client_settings',
  scope:'one_selected_client_file_policy',data_simulated:false,
  client_id:31,client_name:'DebianLab',client_os:'linux',
  observed_epoch:now(),revision:'a'.repeat(64),
  schedule_seconds:{incremental:18000,full:2592000},
  retention_max_counts:{incremental:100,full:10},
  retention_min_counts:{incremental:5,full:2},
  excluded_patterns:'*.log',client_os_verified:false,
  effective_client_folders_verified:false,
  backup_repository_verified:false,automatic_backups_active:false,
  backup_completed:false,restore_verified:false,credentials_stored:false,
  note:'Server policy only'
});
const saved=():UrBackupManagementSaved=>({
  api_version:'v1',source:'urbackup_selected_client_settings_readback',
  scope:'one_selected_client_file_policy',data_simulated:false,
  client_id:31,client_name:'DebianLab',client_os:'linux',
  schedule:'daily',retention:'balanced',exclusions:'developer',
  policy_saved:true,policy_readback_verified:true,
  retention_changed:true,exclusions_changed:true,client_os_verified:false,
  effective_client_folders_verified:false,backup_repository_verified:false,
  automatic_backups_active:false,backup_completed:false,
  restore_verified:false,credentials_stored:false,
  note:'Policy only'
});
function show(status=client,epoch=now()){
  return render(<BackupManagementPanel client={status} platform="linux"
    server={server} csrf="test-csrf" observedEpoch={epoch}/>);
}
describe('Alpha3-53 selected client backup management',()=>{
  it('cannot submit until a fresh restricted policy review and explicit approval',async()=>{
    const inspect=vi.spyOn(api,'urbackupInspectManagement').mockResolvedValue(reviewed());
    const save=vi.spyOn(api,'urbackupSaveManagement').mockResolvedValue(saved());
    show();
    const submit=screen.getByRole('button',{name:'Save reviewed management policy'}) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Restricted UrBackup configuration account'),{target:{value:'policyoperator'}});
    fireEvent.change(screen.getByLabelText('UrBackup policy password (one-time)'),{target:{value:'temporary'}});
    fireEvent.click(screen.getByRole('button',{name:'Review actual server policy'}));
    expect(await screen.findByText(/Current provider-reported values/)).toBeTruthy();
    expect(inspect).toHaveBeenCalledWith('test-csrf','policyoperator','temporary',31,'DebianLab','linux');
    expect((screen.getByLabelText('UrBackup policy password (one-time)') as HTMLInputElement).value).toBe('');
    expect(screen.getByText('*.log')).toBeTruthy();
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Automatic file backup schedule'),{target:{value:'daily'}});
    fireEvent.change(screen.getByLabelText('Maximum file backup counts'),{target:{value:'balanced'}});
    fireEvent.change(screen.getByLabelText('File exclusions (replaces existing rules if changed)'),{target:{value:'developer'}});
    fireEvent.click(screen.getByLabelText(/I have reviewed these policy changes/));
    fireEvent.change(screen.getByLabelText('UrBackup policy password (one-time)'),{target:{value:'once'}});
    expect(submit.disabled).toBe(false);
    fireEvent.click(submit);
    await waitFor(()=>expect(save).toHaveBeenCalledTimes(1));
    expect(save).toHaveBeenCalledWith('test-csrf','policyoperator','once',
      31,'DebianLab','linux','daily','balanced','developer','a'.repeat(64),
      'MANAGE LINUX FILE BACKUPS');
    expect(await screen.findByText(/Client folder scope, automated jobs/)).toBeTruthy();
    expect(screen.queryByRole('region',{name:'Reviewed UrBackup policy'})).toBeNull();
  });

  it('does not enable saves with stale provider observation or offline client',()=>{
    show({...client,online:false} as typeof client);
    expect((screen.getByRole('button',{name:'Review actual server policy'}) as HTMLButtonElement).disabled).toBe(true);
    cleanup();
    show(client,now()-700);
    expect((screen.getByRole('button',{name:'Review actual server policy'}) as HTMLButtonElement).disabled).toBe(true);
  });

  it('rejects a malformed policy review without enabling a write',async()=>{
    vi.spyOn(api,'urbackupInspectManagement').mockResolvedValue({
      ...reviewed(),effective_client_folders_verified:true
    } as unknown as UrBackupManagementInspection);
    show();
    fireEvent.change(screen.getByLabelText('Restricted UrBackup configuration account'),{target:{value:'reader'}});
    fireEvent.change(screen.getByLabelText('UrBackup policy password (one-time)'),{target:{value:'once'}});
    fireEvent.click(screen.getByRole('button',{name:'Review actual server policy'}));
    expect(await screen.findByRole('alert')).toBeTruthy();
    expect(screen.queryByRole('region',{name:'Reviewed UrBackup policy'})).toBeNull();
  });

  it('shows a matching local folder report as operator-supplied, never server-verified',()=>{
    show();
    fireEvent.click(screen.getByText('Check effective client backup folders'));
    const input=screen.getByLabelText('Locally exported UrBackup folder report');
    const report=JSON.stringify({schema:'nexus-local-folder-report-v1',
      source:'urbackupclientctl_list-backupdirs',client_name:'DebianLab',
      observed_epoch:now(),folders:['/home/demo/Documents']});
    fireEvent.change(input,{target:{value:report}});
    const region=screen.getByRole('region',{name:'Local client folder report'});
    expect(within(region).getByText('/home/demo/Documents')).toBeTruthy();
    fireEvent.click(within(region).getByLabelText(/compared these local paths/));
    expect(within(region).getByText(/not independently authenticated/)).toBeTruthy();
    fireEvent.change(input,{target:{value:JSON.stringify({...JSON.parse(report),client_name:'Other'})}});
    expect(screen.queryByRole('region',{name:'Local client folder report'})).toBeNull();
  });
});
