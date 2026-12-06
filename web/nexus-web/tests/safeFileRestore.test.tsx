import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {api,type UrBackupClientsReply,type UrBackupFileVersionsReply} from '../src/api';
import SafeFileRestoreWizard from '../src/SafeFileRestoreWizard';
import {safeRestorePlan,verifiedUrBackupLink} from '../src/safeFileRestore';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const client = {id:31,name:'DebianLab',online:true}
  as UrBackupClientsReply['clients'][number];

describe('Alpha3-56 download-first file recovery',()=>{
  it('allows only HTTPS UrBackup browser origins without session-bearing URLs',()=>{
    expect(verifiedUrBackupLink('https://backups.home/urbackup/'))
      .toBe('https://backups.home/urbackup/');
    for (const entry of [
      'http://backups.home:55414/','https://user:secret@backups.home/',
      'https://backups.home/?ses=token','https://backups.home/#token',
      'javascript:alert(1)','https://localhost/','https://127.0.0.1/',
      'https://backups.home/%2e%2e/private','https://backups.home//evil',
      'https://backups.home/\nlogout','https://backups.home\\evil',
    ]){
      expect(verifiedUrBackupLink(entry)).toBeNull();
    }
  });

  it('refuses traversal, hidden names and unreviewed version labels',()=>{
    expect(safeRestorePlan('DebianLab','2026-12-05 09:30','report.txt')?.restoreVerified)
      .toBe(false);
    for(const entry of ('../data.txt','dir/report.txt','..','.ssh','C:\\Windows\\win.ini',
                        'nested\\file.txt','no\nname.txt')){
      expect(safeRestorePlan('DebianLab','2026-12-05 09:30',entry)).toBeNull();
    }
    expect(safeRestorePlan('DebianLab','','report.txt')).toBeNull();
    expect(safeRestorePlan('DebianLab','VERSION;DELETE','report.txt')).toBeNull();
  });

  it('requires an observed computer, approved server URL and a reviewed recovery plan',()=>{
    render(<SafeFileRestoreWizard client={client} platform="linux"
      serviceObserved={true} csrf="test-csrf"/>);
    const panel=screen.getByRole('region',{name:'Safe file restore'});
    expect(within(panel).getByText(/download it, then recover to a separate folder/)).toBeTruthy();
    const confirm=within(panel).getByLabelText(/I have checked that this HTTPS address/);
    expect((confirm as HTMLInputElement).disabled).toBe(true);
    expect(within(panel).queryByRole('link',{name:/Open UrBackup/})).toBeNull();

    fireEvent.change(within(panel).getByLabelText('UrBackup restore web address (HTTPS)'),
      {target:{value:'https://backups.home/urbackup/'}});
    expect((confirm as HTMLInputElement).disabled).toBe(false);
    fireEvent.click(confirm);
    const link=within(panel).getByRole('link',{name:/Open UrBackup/}) as HTMLAnchorElement;
    expect(link.href).toBe('https://backups.home/urbackup/');
    expect(link.rel).toContain('noopener');

    fireEvent.change(within(panel).getByLabelText(/Backup version shown in UrBackup/),
      {target:{value:'2026-12-05 09:30'}});
    fireEvent.change(within(panel).getByLabelText(/Filename downloaded/),
      {target:{value:'report.txt'}});
    const reviewed=within(panel).getByRole('region',{name:'Reviewed recovery plan'});
    expect(within(reviewed).getByText(/2026-12-05 09:30/)).toBeTruthy();
    expect(within(reviewed).getByText(/New separate folder/)).toBeTruthy();
    fireEvent.click(within(reviewed).getByLabelText(/I checked the chosen backup version/));
    expect(within(reviewed).getByText(/No restore has been executed/)).toBeTruthy();
    expect(within(panel).getByText(/Open Nexus Linux Client → Safe file recovery/)).toBeTruthy();

    fireEvent.change(within(panel).getByLabelText('UrBackup restore web address (HTTPS)'),
      {target:{value:'https://backups.home/?token=secret'}});
    expect(within(panel).queryByRole('link',{name:/Open UrBackup/})).toBeNull();
    expect(within(panel).queryByRole('region',{name:'Reviewed recovery plan'})).toBeNull();
  });

  it('does not allow restore planning without a selected computer',()=>{
    render(<SafeFileRestoreWizard client={null} platform="windows"
      serviceObserved={false} csrf="test-csrf"/>);
    expect(screen.getByText(/Select a computer in the client list above/)).toBeTruthy();
    expect((screen.getByLabelText(/I have checked that this HTTPS address/) as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByText(/In your browser Save As dialogue/)).toBeTruthy();
  });
  it('selects a genuine UrBackup-listed backup ID without downloading or restoring',async()=>{
    const observed=Math.floor(Date.now()/1000);
    const response:UrBackupFileVersionsReply={
      api_version:'v1',source:'urbackup_authenticated_backups_api',
      scope:'one_selected_client_file_version_metadata',
      data_simulated:false,authenticated:true,client_id:31,client_name:'DebianLab',
      observed_epoch:observed,file_versions:[{
        backup_id:103,backuptime_epoch:observed-900,
        kind:'full_file',size_bytes:100000,
        archived:false,delete_pending:false,
      }],returned_count:1,provider_record_count:1,
      limited_to_recent_50:false,file_contents_included:false,
      credentials_stored:false,backup_integrity_verified:false,
      download_available_verified:false,restore_verified:false,
      privileged_actions:false,note:'Provider metadata only',
    };
    const fetchVersions=vi.spyOn(api,'urbackupFileVersions').mockResolvedValue(response);
    const {rerender}=render(<SafeFileRestoreWizard client={client}
      platform="linux" serviceObserved={true} csrf="test-csrf"/>);
    fireEvent.change(screen.getByLabelText('UrBackup restore web address (HTTPS)'),
      {target:{value:'https://backups.home/urbackup/'}});
    fireEvent.click(screen.getByLabelText(/I have checked that this HTTPS address/));
    fireEvent.change(screen.getByLabelText('UrBackup version-reader account'),
      {target:{value:'version-reader'}});
    fireEvent.change(screen.getByLabelText('Version-reader password (one-time)'),
      {target:{value:'single-use'}});
    fireEvent.click(screen.getByRole('button',{name:'Read backup versions'}));
    const listing=await screen.findByRole('region',{name:'Observed file backup versions'});
    fireEvent.click(within(listing).getByRole('button',{name:'Select version'}));
    const version=screen.getByLabelText(/Backup version shown in UrBackup/);
    expect((version as HTMLInputElement).value).toBe('Backup 103');
    fireEvent.change(screen.getByLabelText(/Filename downloaded from the selected backup version/),
      {target:{value:'report.txt'}});
    const plan=screen.getByRole('region',{name:'Reviewed recovery plan'});
    expect(within(plan).getByText(/UrBackup provider-reported version 103/)).toBeTruthy();
    expect(within(plan).getByText(/New separate folder/)).toBeTruthy();
    expect(fetchVersions).toHaveBeenCalledTimes(1);
    expect((screen.getByLabelText('Version-reader password (one-time)') as HTMLInputElement).value).toBe('');
    rerender(<SafeFileRestoreWizard client={{...client,id:44,name:'Other'} as UrBackupClientsReply['clients'][number]}
      platform="linux" serviceObserved={true} csrf="test-csrf"/>);
    expect((screen.getByLabelText(/Backup version shown in UrBackup/) as HTMLInputElement).value).toBe('');
    expect(screen.queryByRole('region',{name:'Observed file backup versions'})).toBeNull();
  });

});
