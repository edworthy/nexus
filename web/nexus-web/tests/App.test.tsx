import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within, cleanup } from '@testing-library/react';
import App from '../src/App';
import { api, ApiError, type Me, type HostTelemetry, type NetworkLive, type NetworkHistory, type BackupTargets, type SmbServiceStatus, type DiskInventory, type UrBackupStatus, type UrBackupClientsReply } from '../src/api';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const owner:Me={username:'TestOwner',role:'owner',csrf:'test-csrf',expires:1796220000};
const hostSample:HostTelemetry={
  api_version:'v1',source:'linux_kernel_read_only',scope:'nexus_host_only',sampled_at:'2026-12-02T20:10:00+00:00',data_simulated:false,privileged_actions:false,
  hardware:{cpu_model:'AMD Ryzen 5 4600H',cpu_vendor:'AMD',manufacturer:'Fixture manufacturer',product:'Fixture host'},
  graphics:[{device:'card0',name:'AMD Renoir Radeon Graphics',vendor_id:'0x1002',device_id:'0x1636',driver:'amdgpu',usage_percent:7,status:'available',load_source:'drm_gpu_busy_percent',reported_vram_total_bytes:536870912,reported_vram_used_bytes:134217728}],
  system:{os:'Debian GNU/Linux 13',debian_version:'13.8',kernel:'6.12.0-test',architecture:'x86_64'},cpu:{status:'available',usage_percent:18.3,logical_cores:8},
  memory:{status:'available',usage_percent:62.5,used_bytes:5368709120,total_bytes:8589934592},
  uptime:{status:'available',seconds:98766},
  root_filesystem:{status:'available',path:'/',usage_percent:45.2,total_bytes:268435456000,available_bytes:133143986176},
  temperatures:{status:'available',readings:[{label:'CPU Package',celsius:48.5,source:'hwmon'}]},
  services:{'nexus-core':'active','nexus-auth':'active','nexus-helper':'inactive'},unavailable:[]
};
const networkSample:NetworkLive={
  api_version:'v1',source:'linux_proc_net_dev',scope:'nexus_host_interfaces_only',data_simulated:false,
  sampled_at:'2026-12-02T20:30:00+00:00',status:'available',
  physical_totals:{status:'available',rx_mbps:8,tx_mbps:4},
  interfaces:[{name:'eth0',kind:'physical',physical_total:true,status:'available',rx_mbps:8,tx_mbps:4},
    {name:'br0',kind:'bridge',physical_total:false,status:'available',rx_mbps:8,tx_mbps:4}],
  history_recording:'persistent_5m_and_1h',web_destinations:'not_collected',client_attribution:'not_available_without_gateway'
};
const historySample:NetworkHistory={api_version:'v1',source:'linux_proc_net_dev',scope:'nexus_host_interfaces_only',data_simulated:false,
  status:'available',period:'24h',sampled_at:'2026-12-02T20:30:00+00:00',resolution_seconds:300,
  aggregate:'physical_nics_only',points:[{start_epoch:1796243400,rx_bytes:10000000,tx_bytes:5000000,observed_seconds:10}]};
const targetSample:BackupTargets={
  api_version:'v1',source:'linux_mountinfo_statvfs_read_only',
  scope:'nexus_host_local_mounts',sampled_at:'2026-12-04T15:11:00Z',
  data_simulated:false,status:'available',candidate_count:1,
  repository_status:'not_configured',smb_status:'not_configured',
  privileged_actions:false,note:'Not a confirmed backup disk',
  mounts:[{mountpoint:'/srv/backups',filesystem:'ext4',device:'8:3',
    available_bytes:220*1024**3,capacity_bytes:800*1024**3,
    status:'candidate_unverified',reasons:[],
    mount_scope:'nexus_core_process_namespace',eligible_for_automated_backup:false,
    operator_must_verify_independent_disk:true}]
};
const smbSample:SmbServiceStatus={
  api_version:'v1',source:'systemd_read_only',status:'inactive',enabled:false,
  privileged_actions:false,configured_shares:'unverified',firewall_verified:false,
  windows_linux_access_verified:false,backup_restore_verified:false,
  staged_previews:{status:'empty',count:0,shares:[],preview_contents_read:false,
    active:false,privileged_actions:false,note:'No inactive preview files are present.'},
  note:'Service state alone is not proof of safe SMB access'
};
const urbackupSample:UrBackupStatus={
  api_version:'v1',source:'local_dpkg_systemd_read_only',scope:'nexus_host_only',
  data_simulated:false,package:'urbackup-server',package_status:'installed',
  service_unit:'urbackupsrv.service',service_status:'active',service_active:true,
  service_enabled:null,local_web_port:{host:'127.0.0.1',port:55414,
    status:'reachable_unverified',transport:'tcp_connect_only',
    service_identity_verified:false,client_status_read:false},
    backup_engine_integrated:false,backup_repository_verified:false,
  client_backups_verified:false,restore_verified:false,privileged_actions:false,
  note:'Local package and unit observations only.'
};
const urbackupClients:UrBackupClientsReply={
  api_version:'v1',source:'urbackup_authenticated_status_api',scope:'local_urbackup_status_only',
  data_simulated:false,authenticated:true,observed_epoch:1796497200,client_count:2,
  credentials_stored:false,client_ips_included:false,restore_verified:false,
  privileged_actions:false,note:'UrBackup reported status only',
  clients:[{id:1,name:'Laptop Alpha',online:true,last_file_backup_epoch:1734000000,
      last_image_backup_epoch:null,file_status:'reported_ok',image_status:'unknown'},
    {id:2,name:'Desktop Beta',online:false,last_file_backup_epoch:null,
      last_image_backup_epoch:null,file_status:'unknown',image_status:'unknown'}]
};
const diskSample:DiskInventory={api_version:'v1',source:'linux_sysfs_read_only',scope:'nexus_host_block_devices_only',data_simulated:false,
  status:'available',sampled_at:'2026-12-05T17:00:00Z',device_count:1,inventory_truncated:false,
  smart_monitoring:'enabled',filesystem_detection:'udev_metadata_read_only',mount_scope:'nexus_core_service_namespace',
  unassigned_detection:'candidates_only_never_authorized',privileged_operations:false,
  disks:[{name:'sda',sysfs_dev:'8:0',stable_id:null,identity_status:'duplicate_reported_id',identity_conflicts:['serial'],
    wwid:'wwn-123',serial:'same-serial',model:'Example disk',vendor:'Example',capacity_bytes:1000000000000,
    media:'ssd',read_only:false,removable:false,filesystem:'unknown',filesystem_uuid:null,mount_status:'unknown',mountpoints:[],partitions:[],
    smart:{status:'unavailable',health:'unknown',temperature_c:null,reason:'identity_not_validated'},assignment:'unknown',eligible_for_pool:false}]};
function loggedIn(me:Me=owner){
  vi.spyOn(api,'status').mockResolvedValue({setup_required:false,https:true,remote_access:false});
  vi.spyOn(api,'me').mockResolvedValue(me);
  vi.spyOn(api,'metrics').mockResolvedValue(hostSample);
  vi.spyOn(api,'buildInfo').mockResolvedValue({status:'installed',source:'dpkg_database',package:'nexus-suite',version:'0.1.0~alpha3-23'});
  vi.spyOn(api,'networkLive').mockResolvedValue(networkSample);
  vi.spyOn(api,'networkHistory').mockResolvedValue(historySample);
  vi.spyOn(api,'backupTargets').mockResolvedValue(targetSample);
  vi.spyOn(api,'smbStatus').mockResolvedValue(smbSample);
  vi.spyOn(api,'urbackupStatus').mockResolvedValue(urbackupSample);
  vi.spyOn(api,'capabilities').mockResolvedValue({api_version:'v1',data:[
    {id:'core',name:'Nexus Core',state:'ready_local_api',description:'Test core',actions_enabled:false,data_verified:true},
    {id:'recovery',name:'Network Recovery',state:'detected_unverified',description:'Not proven',actions_enabled:false,data_verified:false},
    {id:'backup',name:'UrBackup',state:'not_integrated',description:'Not yet',actions_enabled:false,data_verified:false},
    {id:'storage',name:'Drive Extender',state:'not_integrated',description:'Not yet',actions_enabled:false,data_verified:false}
  ]});
}
describe('B013 recent file-backup records and warnings',()=>{
  it('shows only selected-client recent records and provider warnings, not backup success',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    const clients:UrBackupClientsReply={...urbackupClients,observed_epoch:now,
      client_count:1,clients:[{id:17,name:'Windows History Test',online:true,
        last_file_backup_epoch:now-100,last_image_backup_epoch:null,
        file_status:'reported_not_ok',image_status:'unknown'}]};
    vi.spyOn(api,'urbackupClients').mockResolvedValue(clients);
    const query=vi.spyOn(api,'urbackupFileHistory').mockResolvedValue({
      api_version:'v1',source:'urbackup_status_and_lastacts',
      scope:'selected_client_recent_file_activity_only',data_simulated:false,
      client_id:17,client_name:'Windows History Test',observed_epoch:now,
      client_online:true,last_file_backup_epoch:now-100,
      last_file_status:'reported_not_ok',last_file_issue_count:2,
      activity_window_limited:true,
      recent_file_records:[{record_id:55,kind:'full_file',size_bytes:1048576,
        duration_seconds:180,result:'provider_recorded',restore_verified:false}],
      warning_codes:['provider_file_warning','provider_issues_nonzero'],
      backup_integrity_verified:false,restore_verified:false,
      credentials_stored:false,note:'Provider reported metadata only.'
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'statususer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'temporary-status-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Windows History Test'});
    fireEvent.change(screen.getByLabelText('Choose your Windows test computer (operator selected)'),
      {target:{value:'17'}});
    fireEvent.change(screen.getByLabelText('UrBackup history account'),
      {target:{value:'historyreader'}});
    fireEvent.change(screen.getByLabelText('History password (one-time)'),
      {target:{value:'temporary-history-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read recent file-backup history'}));
    const panel=await screen.findByLabelText('Observed file-backup history');
    expect(within(panel).getByText('UrBackup reports a problem')).toBeTruthy();
    expect(within(panel).getByText('UrBackup reports a nonzero file-backup issue count.')).toBeTruthy();
    expect(within(panel).getByText(/Record #55/)).toBeTruthy();
    expect(within(panel).getByText(/File integrity and recovery remain unverified/)).toBeTruthy();
    expect(await screen.findByText('Review status: provider warning')).toBeTruthy();
    expect(screen.getByRole('option',{name:/Record #55.*Full file/})).toBeTruthy();
    expect(query).toHaveBeenCalledWith('test-csrf','historyreader',
      'temporary-history-secret',17,'Windows History Test');
    expect((screen.getByLabelText('History password (one-time)') as HTMLInputElement).value).toBe('');
    expect(screen.queryByText('Restore verified')).toBeNull();
  });

  it('does not display an invented empty history on provider denial',async()=>{
    loggedIn();
    const clients:UrBackupClientsReply={...urbackupClients,client_count:1,
      clients:[{id:17,name:'Windows History Test',online:true,
        last_file_backup_epoch:null,last_image_backup_epoch:null,
        file_status:'unknown',image_status:'unknown'}]};
    vi.spyOn(api,'urbackupClients').mockResolvedValue(clients);
    vi.spyOn(api,'urbackupFileHistory').mockRejectedValue(new ApiError(503,'urbackup_history_unavailable'));
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),{target:{value:'reader'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),{target:{value:'temporary-pass'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Windows History Test'});
    fireEvent.change(screen.getByLabelText('Choose your Windows test computer (operator selected)'),
      {target:{value:'17'}});
    fireEvent.change(screen.getByLabelText('UrBackup history account'),{target:{value:'reader'}});
    fireEvent.change(screen.getByLabelText('History password (one-time)'),{target:{value:'bad-pass'}});
    fireEvent.click(screen.getByRole('button',{name:'Read recent file-backup history'}));
    expect(await screen.findByText(/Recent backup history unavailable/)).toBeTruthy();
    expect(screen.queryByLabelText('Observed file-backup history')).toBeNull();
    expect(screen.getByText('Review status: history missing')).toBeTruthy();
  });
});
describe('B013 one-time progress and local restore check',()=>{
  it('shows only observed file-backup progress without inferring completion',async()=>{
    loggedIn();
    const client:UrBackupClientsReply={...urbackupClients,
      observed_epoch:Math.floor(Date.now()/1000),
      client_count:1,
      clients:[{id:17,name:'Windows Progress PC',online:true,
        last_file_backup_epoch:null,last_image_backup_epoch:null,
        file_status:'unknown',image_status:'unknown'}]};
    vi.spyOn(api,'urbackupClients').mockResolvedValue(client);
    const read=vi.spyOn(api,'urbackupFileProgress').mockResolvedValue({
      api_version:'v1',source:'urbackup_authenticated_progress_api',
      scope:'selected_client_file_actions_only',data_simulated:false,
      client_id:17,client_name:'Windows Progress PC',
      observed_epoch:Math.floor(Date.now()/1000),
      progress_state:'active_file_actions',
      actions:[{action_id:40,kind:'full_file',percent:100}],
      backup_completed:false,restore_verified:false,credentials_stored:false,
      note:'No proof of completion'
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'statusreader'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'statuspass'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Windows Progress PC'});
    fireEvent.change(screen.getByLabelText('Choose your Windows test computer (operator selected)'),
      {target:{value:'17'}});
    fireEvent.change(screen.getByLabelText('UrBackup progress account'),
      {target:{value:'progressreader'}});
    fireEvent.change(screen.getByLabelText('Progress password (one-time)'),
      {target:{value:'progresspass'}});
    fireEvent.click(screen.getByRole('button',{name:'Read file-backup progress'}));
    expect(await screen.findByText('1 active file-backup action(s) reported')).toBeTruthy();
    expect(screen.getByText(/100.0% reported/)).toBeTruthy();
    expect(screen.getByText(/A reported 100% or disappearing action is not proof/)).toBeTruthy();
    expect(read).toHaveBeenCalledWith('test-csrf','progressreader','progresspass',
      17,'Windows Progress PC');
    expect((screen.getByLabelText('Progress password (one-time)') as HTMLInputElement).value).toBe('');
    expect(screen.queryByText('Backup completed')).toBeNull();
  });

  it('does not offer a progress request without a chosen client',async()=>{
    loggedIn();
    const read=vi.spyOn(api,'urbackupFileProgress');
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    const request=await screen.findByRole('button',{name:'Read file-backup progress'}) as HTMLButtonElement;
    expect(request.disabled).toBe(true);
    expect(screen.queryByText('Local file bytes match')).toBeNull();
    expect(read).not.toHaveBeenCalled();
  });
});
describe('B013 owner-confirmed full-file backup start',()=>{
  it('surfaces Restore files and a default no-overwrite download-first guide',async()=>{
    loggedIn();
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(screen.getByRole('button',{name:'Restore files'})).toBeTruthy();
    const wizard=screen.getByRole('region',{name:'Safe file restore'});
    expect(within(wizard).getByRole('heading',{name:'Restore a file safely'})).toBeTruthy();
    expect(within(wizard).getByText(/select the version in UrBackup/)).toBeTruthy();
    expect(within(wizard).queryByRole('link',{name:/Open UrBackup/})).toBeNull();
    expect(screen.queryByText('Restore verified')).toBeNull();
  });

  it('offers an opt-in Back Up Now watch while never treating 100 percent as verified completion',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    vi.spyOn(api,'urbackupClients').mockResolvedValue({
      ...urbackupClients,observed_epoch:now,client_count:1,
      clients:[{id:10,name:'Windows Test PC',online:true,
        last_file_backup_epoch:null,last_image_backup_epoch:null,
        file_status:'unknown',image_status:'unknown'}]
    });
    const start=vi.spyOn(api,'urbackupStartFile').mockResolvedValue({
      api_version:'v1',source:'urbackup_start_backup_api',
      scope:'one_client_full_file_only',data_simulated:false,
      client_id:10,client_name:'Windows Test PC',requested_type:'full_file',
      request_state:'accepted_unverified',backup_completed:false,
      restore_verified:false,credentials_stored:false,note:'Request only'
    });
    const progress=vi.spyOn(api,'urbackupFileProgress').mockResolvedValue({
      api_version:'v1',source:'urbackup_authenticated_progress_api',
      scope:'selected_client_file_actions_only',data_simulated:false,
      client_id:10,client_name:'Windows Test PC',observed_epoch:now,
      progress_state:'active_file_actions',
      actions:[{action_id:8,kind:'full_file',percent:100}],
      backup_completed:false,restore_verified:false,credentials_stored:false,note:'Provider snapshot'
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(screen.getByRole('button',{name:'Back Up Now'})).toBeTruthy();
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'observer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'status-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Windows Test PC'});
    fireEvent.change(screen.getByLabelText('Choose your Windows test computer (operator selected)'),
      {target:{value:'10'}});
    fireEvent.change(screen.getByLabelText('UrBackup backup-start account'),
      {target:{value:'backupoperator'}});
    fireEvent.change(screen.getByLabelText('Backup-start password (one-time)'),
      {target:{value:'monitor-secret'}});
    fireEvent.change(screen.getByLabelText('Type START WINDOWS FILE BACKUP to confirm'),
      {target:{value:'START WINDOWS FILE BACKUP'}});
    fireEvent.click(screen.getByLabelText(/Watch live progress for three minutes/));
    fireEvent.click(screen.getByRole('button',{name:'Request full file backup'}));
    expect(await screen.findByText(/UrBackup accepted the full-file backup request/)).toBeTruthy();
    const live=await screen.findByRole('region',{name:'Live backup monitoring'});
    expect(await within(live).findByText('Progress reported: 100.0%')).toBeTruthy();
    expect(within(live).getByText(/Backup integrity independently verified: No/)).toBeTruthy();
    expect(start).toHaveBeenCalledTimes(1);
    expect(progress).toHaveBeenCalledWith('test-csrf','backupoperator','monitor-secret',10,'Windows Test PC');
    fireEvent.click(within(live).getByRole('button',{name:'Stop watching (backup continues)'}));
    expect(within(live).getByText(/Monitoring stopped/)).toBeTruthy();
    expect(start).toHaveBeenCalledTimes(1);
    expect((screen.getByLabelText('Backup-start password (one-time)') as HTMLInputElement).value).toBe('');
  });

  it('requires explicit confirmation and never calls a backup completed',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    const fresh:UrBackupClientsReply={...urbackupClients,observed_epoch:now,
      client_count:1,clients:[{id:10,name:'Windows Test PC',online:true,
        last_file_backup_epoch:null,last_image_backup_epoch:null,
        file_status:'unknown',image_status:'unknown'}]};
    vi.spyOn(api,'urbackupClients').mockResolvedValue(fresh);
    const start=vi.spyOn(api,'urbackupStartFile').mockResolvedValue({
      api_version:'v1',source:'urbackup_start_backup_api',
      scope:'one_client_full_file_only',data_simulated:false,
      client_id:10,client_name:'Windows Test PC',requested_type:'full_file',
      request_state:'accepted_unverified',backup_completed:false,
      restore_verified:false,credentials_stored:false,note:'Request only'});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'observer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'status-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Windows Test PC'});
    fireEvent.change(screen.getByLabelText('Choose your Windows test computer (operator selected)'),
      {target:{value:'10'}});
    const button=screen.getByRole('button',{name:'Request full file backup'}) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('UrBackup backup-start account'),
      {target:{value:'backupoperator'}});
    fireEvent.change(screen.getByLabelText('Backup-start password (one-time)'),
      {target:{value:'start-secret'}});
    fireEvent.change(screen.getByLabelText('Type START WINDOWS FILE BACKUP to confirm'),
      {target:{value:'START WINDOWS FILE BACKUP'}});
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    expect(await screen.findByText(/UrBackup accepted the full-file backup request/)).toBeTruthy();
    expect(start).toHaveBeenCalledWith('test-csrf','backupoperator','start-secret',
      10,'Windows Test PC','START WINDOWS FILE BACKUP');
    expect((screen.getByLabelText('Backup-start password (one-time)') as HTMLInputElement).value).toBe('');
    expect(screen.getByText(/Completion and restore remain unverified/)).toBeTruthy();
    expect(button.disabled).toBe(true);
    expect(screen.queryByText('Backup completed')).toBeNull();
  });

  it('does not start when client snapshot is stale or owner is unavailable',async()=>{
    loggedIn();
    const fresh:UrBackupClientsReply={...urbackupClients,
      observed_epoch:Math.floor(Date.now()/1000)-700};
    vi.spyOn(api,'urbackupClients').mockResolvedValue(fresh);
    const start=vi.spyOn(api,'urbackupStartFile');
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'observer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'status-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Laptop Alpha'});
    fireEvent.change(screen.getByLabelText('Choose your Windows test computer (operator selected)'),
      {target:{value:'1'}});
    fireEvent.change(screen.getByLabelText('UrBackup backup-start account'),
      {target:{value:'backupoperator'}});
    fireEvent.change(screen.getByLabelText('Backup-start password (one-time)'),
      {target:{value:'start-secret'}});
    fireEvent.change(screen.getByLabelText('Type START WINDOWS FILE BACKUP to confirm'),
      {target:{value:'START WINDOWS FILE BACKUP'}});
    expect((screen.getByRole('button',{name:'Request full file backup'}) as HTMLButtonElement).disabled).toBe(true);
    expect(start).not.toHaveBeenCalled();
  });
});
describe('Alpha3-49 one-time Linux setup helper',()=>{
  it('copies a reviewed local sudo command without starting a backup or changing the server',async()=>{
    loggedIn();
    const start=vi.spyOn(api,'urbackupStartFile');
    const clipboard=vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(window.navigator,'clipboard',{
      configurable:true,value:{writeText:clipboard}
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.click(screen.getByRole('button',{name:'Linux backups'}));
    const easy=screen.getByLabelText('Easy Linux backup setup');
    expect(within(easy).getByText(/Client says/)).toBeTruthy();
    expect(within(easy).getByText(/Server-managed/)).toBeTruthy();
    fireEvent.click(within(easy).getByRole('button',{name:'Copy one-time setup command'}));
    await waitFor(()=>expect(clipboard).toHaveBeenCalledTimes(1));
    expect(clipboard.mock.calls[0][0]).toContain(
      'sudo urbackupclientctl add-backupdir --path "$HOME/NexusBackupTest"');
    const preset=within(easy).getByLabelText('What would you like to protect?');
    fireEvent.change(preset,{target:{value:'documents'}});
    fireEvent.click(within(easy).getByRole('button',{name:'Copy one-time setup command'}));
    await waitFor(()=>expect(clipboard).toHaveBeenCalledTimes(2));
    expect(clipboard.mock.calls[1][0]).toContain('--path "$HOME/Documents"');
    expect(start).not.toHaveBeenCalled();
  });
});
describe('Alpha3-50 console-controlled backup scheduling',()=>{
  it('saves one Linux file schedule only after selected client and owner confirmation',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    vi.spyOn(api,'urbackupClients').mockResolvedValue({
      ...urbackupClients,observed_epoch:now,client_count:1,
      clients:[{id:31,name:'DebianLab',online:true,last_file_backup_epoch:null,
        last_image_backup_epoch:null,file_status:'unknown',image_status:'unknown'}]
    });
    const save=vi.spyOn(api,'urbackupConfigureSchedule').mockResolvedValue({
      api_version:'v1',source:'urbackup_client_settings_readback',
      scope:'one_selected_client_schedule',data_simulated:false,
      client_id:31,client_name:'DebianLab',client_os:'linux',
      backup_mode:'files',schedule:'standard',policy_saved:true,
      policy_readback_verified:true,client_os_verified:false,
      client_backup_folders_verified:false,global_image_enabled_verified:false,
      automatic_backups_active:false,backup_repository_verified:false,
      backup_completed:false,restore_verified:false,credentials_stored:false,
      note:'Schedule only'
    });
    const {container}=render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.click(screen.getByRole('button',{name:'Linux backups'}));
    const setup=within(container).getByRole('region',{name:'Console backup policy setup'});
    expect(within(setup).getByText(/Select a computer from the observed list/)).toBeTruthy();
    expect(within(setup).queryByRole('option',{name:/volume image/})).toBeNull();
    const submit=within(setup).getByRole('button',{name:'Save automatic backup policy'}) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('UrBackup status account'),{target:{value:'reader'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),{target:{value:'once'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'DebianLab'});
    fireEvent.change(screen.getByLabelText('Choose your Linux test computer (operator selected)'),{target:{value:'31'}});
    fireEvent.change(within(setup).getByLabelText('UrBackup configuration account'),
      {target:{value:'configuser'}});
    fireEvent.change(within(setup).getByLabelText('Configuration password (one-time)'),
      {target:{value:'one-time-password'}});
    expect(submit.disabled).toBe(true);
    fireEvent.click(within(setup).getByLabelText(
      'I authorise changing the backup schedule for the selected Linux computer.'));
    expect(submit.disabled).toBe(false);
    fireEvent.click(submit);
    expect(await within(setup).findByText(/returned and read back the selected client schedule/)).toBeTruthy();
    expect(save).toHaveBeenCalledWith(
      'test-csrf','configuser','one-time-password',31,'DebianLab',
      'linux','files','standard','CONFIGURE LINUX FILE BACKUPS');
    expect((within(setup).getByLabelText('Configuration password (one-time)') as HTMLInputElement).value).toBe('');
    expect(within(setup).getByText(/returned and read back the selected client schedule/).textContent)
      .toContain('not confirm your folders');
  });

  it('offers Windows C volume image mode and refuses made-up complete recovery',async()=>{
    loggedIn();
    const {container}=render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    const setup=within(container).getByRole('region',{name:'Console backup policy setup'});
    expect(within(setup).getByRole('option',{name:'Windows C: volume image'})).toBeTruthy();
    expect(within(setup).getByRole('option',{name:'Files + Windows C: image'})).toBeTruthy();
    fireEvent.change(within(setup).getByLabelText('What should be backed up?'),
      {target:{value:'both'}});
    expect(within(setup).getByText(/not an independently verified entire-disk/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Linux backups'}));
    expect(within(within(container).getByRole('region',{name:'Console backup policy setup'}))
      .queryByRole('option',{name:/volume image/})).toBeNull();
    expect((within(within(container).getByRole('region',{name:'Console backup policy setup'}))
      .getByLabelText('What should be backed up?') as HTMLSelectElement).value).toBe('files');
  });

  it('never shows configuration actions to non-owner sessions',async()=>{
    loggedIn({...owner,role:'viewer'});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(screen.queryByRole('region',{name:'Console backup policy setup'})).toBeNull();
  });
});
describe('B015 Linux UrBackup first file backup',()=>{
  it('shows Linux setup and requires the client, OS attestation and exact confirmation',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    const clients:UrBackupClientsReply={
      ...urbackupClients,observed_epoch:now,client_count:1,
      clients:[{id:31,name:'DebianLab',online:true,
        last_file_backup_epoch:null,last_image_backup_epoch:null,
        file_status:'unknown',image_status:'unknown'}]
    };
    vi.spyOn(api,'urbackupClients').mockResolvedValue(clients);
    const start=vi.spyOn(api,'urbackupStartFile').mockResolvedValue({
      api_version:'v1',source:'urbackup_start_backup_api',
      scope:'one_client_full_file_only',data_simulated:false,
      client_id:31,client_name:'DebianLab',requested_type:'full_file',
      request_state:'accepted_unverified',backup_completed:false,
      restore_verified:false,credentials_stored:false,
      note:'Provider accepted the request only'
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    const linuxMode=screen.getByRole('button',{name:'Linux backups'});
    fireEvent.click(linuxMode);
    expect(linuxMode.getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByRole('heading',{name:'Linux first file backup'})).toBeTruthy();
    expect(screen.getByLabelText('Easy Linux backup setup')).toBeTruthy();
    // The advanced guide also contains add-backupdir. Identify only
    // the generated one-time command, not both snippets in the DOM.
    expect(within(screen.getByLabelText('Easy Linux backup setup'))
      .getByText(/^mkdir -p "\$HOME\/NexusBackupTest" && sudo urbackupclientctl add-backupdir --path/)).toBeTruthy();
    // <details> keeps its children in the DOM while collapsed. Test the
    // actual disclosure state, not whether queryByRole can find a child.
    const advancedSummary=screen.getByText('Advanced: backup progress, history, errors and restore checks');
    const advancedDetails=advancedSummary.closest('details') as HTMLDetailsElement;
    expect(advancedDetails).toBeTruthy();
    expect(advancedDetails.open).toBe(false);
    fireEvent.click(advancedSummary);
    expect(advancedDetails.open).toBe(true);
    expect(within(advancedDetails).getByRole('heading',{name:'Compare a Linux test-file restore'})).toBeTruthy();
    expect(within(advancedDetails).getByRole('button',{name:'Read file-backup progress'})).toBeTruthy();
    const choice=screen.getByLabelText('Choose your Linux test computer (operator selected)') as HTMLSelectElement;
    expect(choice.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('UrBackup status account'),
      {target:{value:'statusreader'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'one-time-status'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'DebianLab'});
    fireEvent.change(choice,{target:{value:'31'}});
    const confirmLinux=screen.getByLabelText(
      'I confirm this is my Linux machine and authorise one full file-backup request.'
    ) as HTMLInputElement;
    const submit=screen.getByRole('button',{name:'Start first Linux backup'}) as HTMLButtonElement;
    expect(confirmLinux.checked).toBe(false);
    fireEvent.change(screen.getByLabelText('UrBackup backup-start account'),
      {target:{value:'backupoperator'}});
    fireEvent.change(screen.getByLabelText('Backup-start password (one-time)'),
      {target:{value:'one-time-start-secret'}});
    // No typed confirmation is necessary: the exact phrase is supplied
    // internally after a separate explicit user checkbox and start click.
    expect(screen.queryByLabelText('Type START LINUX FILE BACKUP to confirm')).toBeNull();
    expect(submit.disabled).toBe(true);
    fireEvent.click(confirmLinux);
    expect(submit.disabled).toBe(false);
    fireEvent.click(submit);
    expect(await screen.findByText(/UrBackup accepted the full-file backup request/)).toBeTruthy();
    expect(start).toHaveBeenCalledWith(
      'test-csrf','backupoperator','one-time-start-secret',
      31,'DebianLab','START LINUX FILE BACKUP');
    expect((screen.getByLabelText('Backup-start password (one-time)') as HTMLInputElement).value).toBe('');
    expect(submit.disabled).toBe(true);
    expect(screen.queryByText('Restore verified')).toBeNull();
  });

  it('switches platforms without retaining selected client or Linux approval',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    vi.spyOn(api,'urbackupClients').mockResolvedValue({
      ...urbackupClients,observed_epoch:now,client_count:1,
      clients:[{id:31,name:'DebianLab',online:true,
        last_file_backup_epoch:null,last_image_backup_epoch:null,
        file_status:'unknown',image_status:'unknown'}]
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.click(screen.getByRole('button',{name:'Linux backups'}));
    fireEvent.change(screen.getByLabelText('UrBackup status account'),
      {target:{value:'monitor'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'one-time-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'DebianLab'});
    fireEvent.change(screen.getByLabelText('Choose your Linux test computer (operator selected)'),
      {target:{value:'31'}});
    const attest=screen.getByLabelText(
      'I confirm this is my Linux machine and authorise one full file-backup request.'
    ) as HTMLInputElement;
    fireEvent.click(attest);
    expect(attest.checked).toBe(true);
    fireEvent.click(screen.getByRole('button',{name:'Windows backups'}));
    expect((screen.getByLabelText('Choose your Windows test computer (operator selected)') as HTMLSelectElement).value).toBe('');
    expect(screen.queryByLabelText('I confirm this is my Linux machine and authorise one full file-backup request.')).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Linux backups'}));
    expect((screen.getByLabelText('Choose your Linux test computer (operator selected)') as HTMLSelectElement).value).toBe('');
    expect((screen.getByLabelText('I confirm this is my Linux machine and authorise one full file-backup request.') as HTMLInputElement).checked).toBe(false);
  });

  it('does not expose Linux backup start controls to viewer sessions',async()=>{
    loggedIn({...owner,role:'viewer'});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(await screen.findByText(/Only a Nexus owner can request a one-time/)).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Linux backups'})).toBeNull();
    expect(screen.queryByLabelText('Confirmed Linux file backup start')).toBeNull();
  });
});
describe('B013 Windows first file-backup guide',()=>{
  it('shows provider-reported file status for an explicitly selected test computer',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    const fresh:UrBackupClientsReply={
      ...urbackupClients,observed_epoch:now,client_count:1,
      clients:[{id:10,name:'Windows Test PC',online:true,
        last_file_backup_epoch:now-180,last_image_backup_epoch:null,
        file_status:'reported_ok',image_status:'unknown'}]
    };
    vi.spyOn(api,'urbackupClients').mockResolvedValue(fresh);
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(await screen.findByRole('heading',{name:'Windows first file backup'})).toBeTruthy();
    const selection=screen.getByLabelText('Choose your Windows test computer (operator selected)') as HTMLSelectElement;
    expect(selection.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('UrBackup status account'),{target:{value:'observer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),{target:{value:'one-time-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('option',{name:'Windows Test PC'});
    await waitFor(()=>expect(selection.disabled).toBe(false));
    fireEvent.change(selection,{target:{value:'10'}});
    expect(await screen.findByText('UrBackup reports a recent file backup')).toBeTruthy();
    expect(screen.getByText(/independently restore the disposable file/)).toBeTruthy();
    expect(screen.getByText(/no independent backup or restore verification is recorded/)).toBeTruthy();
    expect(screen.queryByText('Restore verified')).toBeNull();
  });
  it('keeps the Windows onboarding client selector hidden from viewer sessions',async()=>{
    loggedIn({...owner,role:'viewer'});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(await screen.findByText(/Only a Nexus owner can request a one-time/)).toBeTruthy();
    expect(screen.queryByLabelText('Choose your Windows test computer (operator selected)')).toBeNull();
  });
});
describe('B014 consolidated computer backup overview',()=>{
  it('shows Add computer with native LAN discovery and a remote pairing fallback',async()=>{
    loggedIn();
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(screen.getByRole('button',{name:'Add computer'})).toBeTruthy();
    const guide=screen.getByRole('region',{name:'Add computer to Nexus'});
    expect(within(guide).getByRole('heading',{name:'Add computer'})).toBeTruthy();
    expect(screen.getByRole('button',{name:'Find computers automatically'})).toBeTruthy();
    expect(screen.getByRole('button',{name:'Read backup client status'})).toBeTruthy();
    expect(screen.getByText(/Computer not found\? Different VLAN/)).toBeTruthy();
    expect(screen.queryByText(/LAN discovery check finished/)).toBeNull();
  });
  it('uses distinct React keys for the backup policy and first-backup workflows',async()=>{
    loggedIn();
    const reactErrors=vi.spyOn(console,'error').mockImplementation(()=>{});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(screen.getByRole('region',{name:'Console backup policy setup'})).toBeTruthy();
    expect(screen.getByRole('heading',{name:'Windows first file backup'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Linux backups'}));
    expect(screen.getByRole('heading',{name:'Linux first file backup'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Windows backups'}));
    expect(screen.getByRole('heading',{name:'Windows first file backup'})).toBeTruthy();
    expect(reactErrors.mock.calls.flat().join(' ')).not.toMatch(/two children with the same key/);
  });
  it('selects a client from the one-time overview and keeps the detailed selector in sync',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    const current:UrBackupClientsReply={...urbackupClients,
      observed_epoch:now,client_count:2,
      clients:[{...urbackupClients.clients[0],
        last_file_backup_epoch:now-200,file_status:'reported_ok',online:true},
        {...urbackupClients.clients[1],online:false}]
    };
    const status=vi.spyOn(api,'urbackupClients').mockResolvedValue(current);
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(screen.getByLabelText('Computer backup overview')).toBeTruthy();
    expect(screen.queryByLabelText('Backup overview counts')).toBeNull();
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'monitor'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'one-time-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    expect(await screen.findByText('2 UrBackup clients reported')).toBeTruthy();
    const list=screen.getByLabelText('UrBackup client status observations');
    expect(within(list).getByText('Laptop Alpha')).toBeTruthy();
    expect(within(list).getByText('Desktop Beta')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Inspect Laptop Alpha'}));
    const selector=screen.getByLabelText('Choose your Windows test computer (operator selected)') as HTMLSelectElement;
    expect(selector.value).toBe('1');
    expect(screen.getByRole('button',{name:'Selected Laptop Alpha'})).toBeTruthy();
    fireEvent.change(selector,{target:{value:'2'}});
    expect(screen.getByRole('button',{name:'Selected Desktop Beta'})).toBeTruthy();
    expect(status).toHaveBeenCalledTimes(1);
  });

  it('rejects malformed provider snapshots before enabling detailed backup actions',async()=>{
    loggedIn();
    vi.spyOn(api,'urbackupClients').mockResolvedValue({
      ...urbackupClients,observed_epoch:999999999999
    });
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'reader'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'one-time-test-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    expect(await screen.findByText(/Client status unavailable/)).toBeTruthy();
    expect(screen.queryByLabelText('UrBackup client status observations')).toBeNull();
    expect((screen.getByLabelText('Choose your Windows test computer (operator selected)') as HTMLSelectElement).disabled).toBe(true);
    expect(screen.queryByRole('button',{name:'Inspect Laptop Alpha'})).toBeNull();
  });

  it('clears the selected client before a new status lookup',async()=>{
    loggedIn();
    const now=Math.floor(Date.now()/1000);
    vi.spyOn(api,'urbackupClients').mockResolvedValue({
      ...urbackupClients,observed_epoch:now});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),
      {target:{value:'monitor'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'temporary'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    await screen.findByRole('button',{name:'Inspect Laptop Alpha'});
    fireEvent.click(screen.getByRole('button',{name:'Inspect Laptop Alpha'}));
    expect(screen.getByRole('button',{name:'Selected Laptop Alpha'})).toBeTruthy();
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),
      {target:{value:'another-temporary'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    expect(await screen.findByRole('button',{name:'Inspect Laptop Alpha'})).toBeTruthy();
    const selector=screen.getByLabelText('Choose your Windows test computer (operator selected)') as HTMLSelectElement;
    expect(selector.value).toBe('');
  });
});
describe('B012 one-time authenticated client inventory',()=>{
  it('shows real reported client timestamps without retaining the password or claiming restore',async()=>{
    loggedIn();
    const lookup=vi.spyOn(api,'urbackupClients').mockResolvedValue(urbackupClients);
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),{target:{value:'statususer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),{target:{value:'temporary-secret'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    expect(await screen.findByText('2 UrBackup clients reported')).toBeTruthy();
    const listed = screen.getByLabelText('UrBackup client status observations');
    expect(within(listed).getByText('Laptop Alpha')).toBeTruthy();
    expect(within(listed).getByText('Desktop Beta')).toBeTruthy();
    expect(lookup).toHaveBeenCalledWith('test-csrf','statususer','temporary-secret');
    expect((screen.getByLabelText('UrBackup password (one-time)') as HTMLInputElement).value).toBe('');
    expect(screen.getByText(/not independent verification of file integrity/)).toBeTruthy();
    expect(screen.queryByText('Restore verified')).toBeNull();
  });
  it('never exposes the client credential form to a viewer',async()=>{
    loggedIn({...owner,role:'viewer'});
    const lookup=vi.spyOn(api,'urbackupClients');
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(await screen.findByText(/Only a Nexus owner can request a one-time/)).toBeTruthy();
    expect(screen.queryByLabelText('UrBackup password (one-time)')).toBeNull();
    expect(lookup).not.toHaveBeenCalled();
  });
  it('shows errors without leaving a false cached client inventory',async()=>{
    loggedIn();
    vi.spyOn(api,'urbackupClients').mockRejectedValue(new ApiError(403,'urbackup_login_denied'));
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    fireEvent.change(await screen.findByLabelText('UrBackup status account'),{target:{value:'observer'}});
    fireEvent.change(screen.getByLabelText('UrBackup password (one-time)'),{target:{value:'bad-pass'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup client status'}));
    expect(await screen.findByText(/UrBackup rejected these credentials/)).toBeTruthy();
    expect(screen.queryByText('Laptop Alpha')).toBeNull();
    expect((screen.getByLabelText('UrBackup password (one-time)') as HTMLInputElement).value).toBe('');
  });
});
describe('B012 UrBackup observation panel',()=>{
  it('shows a detected service without claiming a functioning backup',async()=>{
    loggedIn();
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(await screen.findByText('UrBackup server detection')).toBeTruthy();
    expect(await screen.findByText('Installed (observed)')).toBeTruthy();
    expect(screen.getByText('Running (observed)')).toBeTruthy();
    expect(screen.getByText('Reachable (identity unverified)')).toBeTruthy();
    expect(screen.getByText(/No backups or restores have been independently verified/)).toBeTruthy();
    expect(screen.queryByText('Backups complete')).toBeNull();
  });
  it('does not infer UrBackup installed state when the read-only API fails',async()=>{
    loggedIn();
    vi.mocked(api.urbackupStatus).mockRejectedValue(new Error('offline'));
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Computers & Backup/}));
    expect(await screen.findByText(/UrBackup status unavailable; no installed or running service is inferred/)).toBeTruthy();
    expect(screen.queryByText('Installed (observed)')).toBeNull();
  });
});
describe('connected Glass Console',()=>{
  it('never treats an unconfigured first-run server as a signed-in user',async()=>{
    vi.spyOn(api,'status').mockResolvedValue({setup_required:true,https:true,remote_access:false});
    render(<App/>);
    expect(await screen.findByText('Set up your Nexus.')).toBeTruthy();
    expect(screen.getByText('sudo nexus-suite-setup')).toBeTruthy();
    expect(screen.queryByRole('heading',{name:'Server overview'})).toBeNull();
  });
  it('guides root-authorised browser enrolment and leaves RDP optional',async()=>{
    vi.spyOn(api,'status').mockResolvedValue({setup_required:true,https:true,remote_access:false});
    const enroll=vi.spyOn(api,'enroll').mockResolvedValue({status:'owner_created'});
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Continue to owner setup/}));
    fireEvent.change(screen.getByLabelText('One-time setup code'),{target:{value:'private-code'}});
    fireEvent.change(screen.getByLabelText('Owner username'),{target:{value:'TestOwner'}});
    fireEvent.change(screen.getByLabelText('Owner password (14+ characters)'),{target:{value:'long-test-password'}});
    fireEvent.change(screen.getByLabelText('Confirm password'),{target:{value:'different-password'}});
    fireEvent.click(screen.getByRole('button',{name:'Create owner'}));
    expect(await screen.findByText('Passwords do not match.')).toBeTruthy();
    expect(enroll).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('Confirm password'),{target:{value:'long-test-password'}});
    fireEvent.click(screen.getByRole('button',{name:'Create owner'}));
    expect(await screen.findByText('Owner created')).toBeTruthy();
    expect(enroll).toHaveBeenCalledWith('TestOwner','long-test-password','private-code');
    expect(screen.queryByLabelText('One-time setup code')).toBeNull();
    expect(screen.getByText('Optional Debian remote desktop (RDP)')).toBeTruthy();
    expect(screen.getByRole('button',{name:/Finish setup/})).toBeTruthy();
  });
  it('refuses browser enrolment without successful API response',async()=>{
    vi.spyOn(api,'status').mockResolvedValue({setup_required:true,https:true,remote_access:false});
    vi.spyOn(api,'enroll').mockRejectedValue(new ApiError(403,'enrollment_denied'));
    render(<App/>);
    fireEvent.click(await screen.findByRole('button',{name:/Continue to owner setup/}));
    fireEvent.change(screen.getByLabelText('One-time setup code'),{target:{value:'invalid-code'}});
    fireEvent.change(screen.getByLabelText('Owner username'),{target:{value:'TestOwner'}});
    fireEvent.change(screen.getByLabelText('Owner password (14+ characters)'),{target:{value:'long-test-password'}});
    fireEvent.change(screen.getByLabelText('Confirm password'),{target:{value:'long-test-password'}});
    fireEvent.click(screen.getByRole('button',{name:'Create owner'}));
    expect(await screen.findByText(/Owner setup refused/)).toBeTruthy();
    expect(screen.queryByText('Owner created')).toBeNull();
    expect((screen.getByLabelText('One-time setup code') as HTMLInputElement).value).toBe('');
  });
  it('requires login when there is no authenticated cookie',async()=>{
    vi.spyOn(api,'status').mockResolvedValue({setup_required:false,https:true,remote_access:false});
    vi.spyOn(api,'me').mockRejectedValue(new ApiError(401,'authentication_required'));
    render(<App/>);
    expect(await screen.findByText('Welcome home.')).toBeTruthy();
    expect(screen.queryByRole('heading',{name:'Server overview'})).toBeNull();
  });
  it('shows actual provider states, never sample healthy backups',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    await waitFor(()=>expect(screen.getAllByText('Not integrated').length).toBeGreaterThan(0));
    expect(screen.getAllByText('Detected · not recovery-tested').length).toBeGreaterThan(0);
    expect(screen.queryByText('Last backup succeeded')).toBeNull();
    expect(screen.getByText('No client attribution or destination URLs',{exact:false})).toBeTruthy();
  });
  it('uses concept navigation and keeps planned dashboard panels truthful',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    const nav=screen.getByRole('navigation',{name:'Main navigation'});
    expect(nav.closest('header')?.className).toBe('console-header');
    expect(within(nav).getAllByRole('button')).toHaveLength(9);
    expect(within(nav).getByText('Overview')).toBeTruthy();
    expect(within(nav).getByText('Server Storage')).toBeTruthy();
    expect(within(nav).getByText('Network Health')).toBeTruthy();
    expect(screen.getByText('Individual computer backup data is not connected.')).toBeTruthy();
    expect(screen.getByText('Application inventory is not connected in this build.')).toBeTruthy();
    expect(screen.getByText('No server activity feed is connected on this page.')).toBeTruthy();
    expect(screen.queryByText('All systems healthy')).toBeNull();
    fireEvent.click(within(nav).getByRole('button',{name:/Shared Folders/}));
    expect(await screen.findByRole('heading',{level:2,name:'Shared folders'})).toBeTruthy();
    expect(screen.getByText('Review an observed mount and prepare a read-only SMB plan.')).toBeTruthy();
    expect(screen.getByText('Read-only status')).toBeTruthy();
    expect(within(nav).getByRole('button',{name:/Shared Folders/}).getAttribute('aria-current')).toBe('page');
    expect(screen.getByText('Inactive')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Drive Extender'}));
    expect(await screen.findByText('Backup destination preflight')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'My account'}));
    expect(await screen.findByText('Your local account')).toBeTruthy();
  });
  it('leaves unobserved intervals disconnected in the history line',async()=>{
    loggedIn();
    const now=Date.parse(historySample.sampled_at)/1000;
    const bucket=Math.floor(now/1800)*1800;
    vi.mocked(api.networkHistory).mockResolvedValue({...historySample,points:[
      {start_epoch:bucket-5400,rx_bytes:3000000,tx_bytes:1000000,observed_seconds:10},
      {start_epoch:bucket-1800,rx_bytes:0,tx_bytes:500000,observed_seconds:10}
    ]});
    render(<App/>);
    const chart=await screen.findByRole('img',{name:/24h host physical network traffic/});
    const line=chart.querySelector('.net-line-rx');
    expect(line?.getAttribute('d')?.match(/M/g)).toHaveLength(2);
    expect(line?.getAttribute('d')).not.toContain('L');
    expect(chart.querySelectorAll('.net-point-rx')).toHaveLength(2);
  });
  it('keeps navigation and observed readings available when the theme changes',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByText('18.3%')).toBeTruthy();
    const navigation=screen.getByRole('navigation',{name:'Main navigation'});
    expect(within(navigation).getByRole('button',{name:/Overview/}).getAttribute('aria-current')).toBe('page');
    // Dark is the first-load default. The existing manual light toggle remains.
    expect(screen.getByRole('button',{name:'Switch to light theme'})).toBeTruthy();
    expect(screen.getByText('18.3%')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Switch to light theme'}));
    expect(screen.getByRole('button',{name:'Switch to dark theme'})).toBeTruthy();
    fireEvent.click(within(navigation).getByRole('button',{name:/Server Storage/}));
    expect(within(navigation).getByRole('button',{name:/Server Storage/}).getAttribute('aria-current')).toBe('page');
    expect(await screen.findByText('Backup destination preflight')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Switch to dark theme'}));
    expect(screen.getByRole('button',{name:'Switch to light theme'})).toBeTruthy();
  });
  it('restricts owner management to owner accounts',async()=>{
    loggedIn({...owner,role:'viewer'});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/User Accounts/}));
    expect(await screen.findByText('Access restricted')).toBeTruthy();
    expect(screen.queryByText('Add a viewer')).toBeNull();
  });
  it('fails closed when Core is unavailable',async()=>{
    loggedIn();vi.spyOn(api,'capabilities').mockRejectedValue({status:503});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(await screen.findByText('Nexus Core is unavailable. No module status can be verified.')).toBeTruthy();
    expect(screen.getByText('No verified Core capabilities available. Check the local service and refresh.')).toBeTruthy();
  });
  it('shows only sampled Linux data, not synthetic sensor readings',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(await screen.findByText('18.3%')).toBeTruthy();
    expect(screen.getByText('62.5%')).toBeTruthy();
    expect(screen.getByText('AMD Ryzen 5 4600H')).toBeTruthy();
    expect(screen.getByText('Team Red',{exact:false})).toBeTruthy();
    expect(screen.getByText('Release 13.8',{exact:false})).toBeTruthy();
    expect(screen.getByText('AMD Renoir Radeon Graphics')).toBeTruthy();
    expect(screen.getByText('7.0%')).toBeTruthy();
    expect(await screen.findByText('0.1.0~alpha3-23')).toBeTruthy();
    expect(screen.getByText('CPU Package:',{exact:false})).toBeTruthy();
    expect(screen.getByText('No client attribution or destination URLs',{exact:false})).toBeTruthy();
  });
  it('shows measured CPU threads and AMD sensor values without inventing missing readings',async()=>{
    loggedIn();
    vi.spyOn(api,'metrics').mockResolvedValue({...hostSample,
      cpu_threads:{status:'available',truncated:false,frequency_source:'scaling_cur_freq',threads:[
        {cpu:0,usage_percent:0,status:'available',scaling_khz:3200000,governor:'schedutil',driver:'amd-pstate'},
        {cpu:1,usage_percent:null,status:'warming_up',scaling_khz:null,governor:null,driver:null}]},
      graphics:[{...hostSample.graphics![0],sensors:{gfx_clock_mhz:1500,memory_clock_mhz:null,
        gpu_temperature_celsius:42.1,reported_soc_power_w:7.5,fan_rpm:0,memory_busy_percent:null}}]});
    render(<App/>);
    expect(await screen.findByText('CPU & graphics details')).toBeTruthy();
    fireEvent.click(screen.getByText('CPU & graphics details'));
    const cpu0=(await screen.findByText('CPU 0')).closest('.thread-card') as HTMLElement;
    const cpu1=screen.getByText('CPU 1').closest('.thread-card') as HTMLElement;
    expect(within(cpu0).getByText('0.0%')).toBeTruthy();
    expect(within(cpu0).getByText('3200 MHz · schedutil')).toBeTruthy();
    expect(within(cpu1).getByText('Sampling…')).toBeTruthy();
    expect(within(cpu1).getByText('Frequency unavailable')).toBeTruthy();
    const gpu=screen.getByText('Graphics sensors').closest('section') as HTMLElement;
    expect(within(gpu).getByText('1500 MHz')).toBeTruthy();
    expect(within(gpu).getByText('42.1 °C')).toBeTruthy();
    expect(within(gpu).getByText('7.5 W')).toBeTruthy();
    expect(within(gpu).getByText('0 RPM')).toBeTruthy();
    expect(within(gpu).getAllByText('Unavailable').length).toBe(2);
    expect(within(gpu).getByText(/On APUs, reported SoC power can include the CPU/)).toBeTruthy();
  });
  it('keeps older host samples usable when detailed readings are absent',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByText('CPU & graphics details')).toBeTruthy();
    fireEvent.click(screen.getByText('CPU & graphics details'));
    expect(await screen.findByText('No per-thread readings are available from the host.')).toBeTruthy();
    expect(screen.getByText('18.3%')).toBeTruthy();
  });
  it('leaves failed sensors visibly unavailable, never prints zero degrees',async()=>{
    loggedIn();vi.spyOn(api,'metrics').mockResolvedValue({...hostSample,temperatures:{status:'unavailable',readings:[]},cpu:{status:'warming_up',usage_percent:null}});
    render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(await screen.findByText('Sampling…')).toBeTruthy();
    expect(screen.getByText('No accessible temperature sensors.',{exact:false})).toBeTruthy();
    expect(screen.queryByText('0.0°C')).toBeNull();
  });
  it('shows Team Blue for an Intel processor even when graphics is AMD',async()=>{
    loggedIn();
    vi.spyOn(api,'metrics').mockResolvedValue({...hostSample,hardware:{...hostSample.hardware!,cpu_model:'Intel Core',cpu_vendor:'Intel'}});
    render(<App/>);
    expect(await screen.findByText('Team Blue',{exact:false})).toBeTruthy();
    expect(screen.queryByText('Team Red',{exact:false})).toBeNull();
    expect(screen.getByText('AMD Renoir Radeon Graphics')).toBeTruthy();
  });
  it('shows unknown graphics counters without zero or fabricated build version',async()=>{
    loggedIn();vi.spyOn(api,'buildInfo').mockResolvedValue({status:'unavailable',source:'dpkg_database',package:null,version:null});
    vi.spyOn(api,'metrics').mockResolvedValue({...hostSample,graphics:[{...hostSample.graphics![0],status:'unavailable',usage_percent:null}]});
    render(<App/>);
    expect(await screen.findByText('AMD Renoir Radeon Graphics')).toBeTruthy();
    const gpu=screen.getByText('GPU load').closest('.telemetry-tile')!;
    expect(within(gpu as HTMLElement).getByText('Unavailable')).toBeTruthy();
    expect(within(gpu as HTMLElement).queryByText('0.0%')).toBeNull();
    expect(screen.getByLabelText('Installed Nexus build').textContent).toBe('Build unavailable');
  });
  it('keeps Core capabilities when telemetry API is offline',async()=>{
    loggedIn();vi.spyOn(api,'metrics').mockRejectedValue(new ApiError(503,'metrics_unavailable'));
    render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(await screen.findByText('Host telemetry unavailable — no readings are being inferred.')).toBeTruthy();
    expect(await screen.findByText('0.1.0~alpha3-23')).toBeTruthy();
    expect(screen.getAllByText('Local API responding').length).toBeGreaterThan(0);
    fireEvent.click(screen.getByText('CPU & graphics details'));
    expect(await screen.findByText('No verified host sample is available.')).toBeTruthy();
    expect(screen.queryByText('No supported graphics device was observed.')).toBeNull();
  });
  it('shows actual physical NIC rates and explicitly excludes virtual overlays',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(await screen.findByText('8.00 Mb/s')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/Network Health/}));
    expect(await screen.findByText('Traffic insights')).toBeTruthy();
    expect(screen.getByText('eth0')).toBeTruthy();
    expect(screen.getByText('br0')).toBeTruthy();
    expect(screen.getByText('Web traffic and client breakdown')).toBeTruthy();
    expect(screen.getByText('Not connected',{exact:false})).toBeTruthy();
  });
  it('shows true 24h history and offers a 7d selector without fake bytes',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/Network Health/}));
    expect(await screen.findByText('Historic host traffic')).toBeTruthy();
    expect(screen.getByRole('button',{name:'24 hours'}).getAttribute('aria-pressed')).toBe('true');
    const source=screen.getByRole('img',{name:/24h host physical network traffic/});
    expect(source).toBeTruthy();
    vi.mocked(api.networkHistory).mockResolvedValue({...historySample,period:'7d',resolution_seconds:3600});
    fireEvent.click(screen.getByRole('button',{name:'7 days'}));
    expect(await screen.findByRole('img',{name:/7d host physical network traffic/})).toBeTruthy();
  });
  it('does not show invented zero throughput when Core returns no network data',async()=>{
    loggedIn();vi.spyOn(api,'networkLive').mockRejectedValue(new ApiError(503,'network_unavailable'));
    vi.spyOn(api,'networkHistory').mockRejectedValue(new ApiError(503,'network_unavailable'));
    render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(await screen.findByText('Network counters unavailable — no sample traffic shown.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/Network Health/}));
    expect(screen.getByText('Collecting network history.',{exact:false})).toBeTruthy();
    expect(screen.queryByText('0 Mb/s')).toBeNull();
  });
  it('shows warming-up counters as sampling rather than fabricated rate',async()=>{
    loggedIn();vi.spyOn(api,'networkLive').mockResolvedValue({...networkSample,status:'warming_up',physical_totals:{status:'warming_up',rx_mbps:null,tx_mbps:null}});
    render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect((await screen.findAllByText('Sampling…')).length).toBeGreaterThan(0);
  });
  it('reviews observed backup storage capacity without ever approving or modifying a disk',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText('Backup destination preflight')).toBeTruthy();
    expect(await screen.findByRole('option',{name:'/srv/backups'})).toBeTruthy();
    const selector = screen.getByLabelText('Review an existing mount');
    fireEvent.change(selector,{target:{value:'/srv/backups'}});
    expect(await screen.findByText('Manual review required · never approved')).toBeTruthy();
    expect(screen.getByText('100 GiB required',{exact:false})).toBeTruthy();
    const minimum = screen.getByLabelText('Required free space (GiB)');
    fireEvent.change(minimum,{target:{value:'500'}});
    expect(await screen.findByText('Not recommended for backup use')).toBeTruthy();
    expect(screen.getByText('below required free space')).toBeTruthy();
    expect(screen.queryByText('Backup configured')).toBeNull();
  });
  it('shows duplicate identity separately from unverified SMART health',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockResolvedValue(diskSample);render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText('Example disk')).toBeTruthy();
    const article=screen.getByText('Example disk').closest('article') as HTMLElement;
    expect(within(article).getByText('Duplicate ID')).toBeTruthy();
    expect(within(article).getByText(/Duplicate serial reported/)).toBeTruthy();
    expect(within(article).getByText('SMART unavailable')).toBeTruthy();
    expect(within(article).queryByText('SMART reports passed')).toBeNull();
    expect(within(screen.getByLabelText('Summary of displayed disks')).getByText('Identity conflicts')).toBeTruthy();
    expect(within(article).getByText('same-serial')).toBeTruthy();
  });
  it('shows measured disk read and write rates over the observed interval',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockResolvedValue({...diskSample,disks:[{...diskSample.disks[0],
      identity_status:'unique_reported',identity_conflicts:[],stable_id:'wwid:wwn-123',
      io_activity:{status:'available',reason:'measured',read_bytes_per_second:2048,write_bytes_per_second:0,interval_seconds:2}}]});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    const activity=await screen.findByLabelText('Block activity sda');
    expect(within(activity).getByText('2.0 KiB/s')).toBeTruthy();
    expect(within(activity).getByText('0 B/s')).toBeTruthy();
    expect(within(activity).getByText('Average over 2.0 seconds')).toBeTruthy();
  });
  it('shows sampling and unavailable rates without fabricating zero',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockResolvedValue({...diskSample,disks:[{...diskSample.disks[0],
      io_activity:{status:'warming_up',reason:'first_sample',read_bytes_per_second:null,write_bytes_per_second:null,interval_seconds:null}}]});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    const activity=await screen.findByLabelText('Block activity sda');
    expect(within(activity).getAllByText('Sampling…')).toHaveLength(2);
    expect(within(activity).queryByText('0 B/s')).toBeNull();
  });
  it('keeps older Core disk inventories usable without inventing activity',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockResolvedValue(diskSample);render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    const activity=await screen.findByLabelText('Block activity sda');
    expect(within(activity).getAllByText('Unavailable')).toHaveLength(2);
    expect(within(activity).getByText('I/O activity is not provided by Core.')).toBeTruthy();
  });
  it('explains when a large inventory omits optional disk activity',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockResolvedValue({...diskSample,io_activity_status:'omitted_large_inventory'});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText('Disk activity is unavailable because this inventory exceeds the response size limit.')).toBeTruthy();
    expect(within(screen.getByLabelText('Block activity sda')).queryByText('0 B/s')).toBeNull();
  });
  it('shows an incomplete inventory without suggesting IDs were verified',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockResolvedValue({...diskSample,inventory_truncated:true,
      disks:[{...diskSample.disks[0],identity_status:'inventory_incomplete',identity_conflicts:[]}]});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText(/Disk inventory is incomplete/)).toBeTruthy();
    expect(screen.getByText('Inventory incomplete')).toBeTruthy();
    expect(screen.queryByText('Reported · verify')).toBeNull();
  });
  it('does not invent inventory counts when the disk endpoint fails',async()=>{
    loggedIn();vi.spyOn(api,'disks').mockRejectedValue(new ApiError(503,'disk_inventory_unavailable'));render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText(/Disk inventory is unavailable/)).toBeTruthy();
    expect(screen.queryByLabelText('Summary of displayed disks')).toBeNull();
  });
  it('shows inactive SMB status without suggesting activation or verified access',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText('Private SMB sharing')).toBeTruthy();
    expect(screen.getByText('Inactive')).toBeTruthy();
    expect(screen.getByText(/cannot install, start, stop or edit shares/)).toBeTruthy();
  });
  it('fails closed when local SMB state cannot be verified',async()=>{
    loggedIn();vi.spyOn(api,'smbStatus').mockRejectedValue(new ApiError(503,'smb_status_unavailable'));
    render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText('Private SMB sharing')).toBeTruthy();
    expect(screen.getByText('Unavailable / unverified')).toBeTruthy();
  });
  it('never fabricates target capacity when the live Core endpoint fails',async()=>{
    loggedIn();vi.spyOn(api,'backupTargets').mockRejectedValue(new ApiError(503,'backup_targets_unavailable'));
    render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('button',{name:/Server Storage/}));
    expect(await screen.findByText('Backup destination preflight')).toBeTruthy();
    expect(screen.getByText('Choose a destination to review')).toBeTruthy();
    expect(screen.queryByText('Manual review required · never approved')).toBeNull();
  });
  it('hides the diagnostics download from viewer accounts',async()=>{
    loggedIn({...owner,role:'viewer'});render(<App/>);
    expect(await screen.findByRole('heading',{name:'Server overview'})).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Download redacted support report'})).toBeNull();
  });

});
