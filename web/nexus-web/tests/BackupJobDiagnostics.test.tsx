import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import BackupJobDiagnostics from '../src/BackupJobDiagnostics';
import {api,ApiError,type UrBackupClientsReply,type UrBackupJobDiagnosticReply} from '../src/api';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const client:UrBackupClientsReply['clients'][number]={
  id:17,name:'WindowsQA',online:true,last_file_backup_epoch:null,
  last_image_backup_epoch:null,file_status:'unknown',image_status:'unknown'
};
const report:UrBackupJobDiagnosticReply={
  api_version:'v1',source:'urbackup_authenticated_logs_list',
  scope:'selected_client_file_job_log_counts_only',data_simulated:false,
  client_id:17,client_name:'WindowsQA',
  observed_epoch:Math.floor(Date.now()/1000),log_window_limited:true,
  job_warnings:[{job_log_id:55,kind:'full_file',errors:2,warnings:1,
    severity:'errors_reported',raw_messages_read:false,
    backup_completed:false,restore_verified:false}],
  diagnostic_state:'warnings_observed',
  raw_messages_read:false,raw_paths_included:false,
  credentials_stored:false,backup_completed:false,
  restore_verified:false,note:'Only counts'
};
const supply=()=>{
  fireEvent.change(screen.getByLabelText('UrBackup logs account'),
    {target:{value:'logsreader'}});
  fireEvent.change(screen.getByLabelText('Logs password (one-time)'),
    {target:{value:'secret-password'}});
  fireEvent.click(screen.getByRole('button',{name:'Read file-backup warnings'}));
};

describe('B013 selected-client read-only job log diagnostics',()=>{
  it('shows bounded provider warning/error counts and clears one-time password',async()=>{
    const lookup=vi.spyOn(api,'urbackupJobDiagnostics').mockResolvedValue(report);
    render(<BackupJobDiagnostics client={client} csrf="csrf" serviceObserved/>);
    supply();
    const observed=await screen.findByLabelText('Observed file-backup diagnostics');
    expect(observed.textContent).toContain('1 selected-client file job(s)');
    expect(observed.textContent).toContain('Job log #55');
    expect(observed.textContent).toContain('2 error(s)');
    expect(lookup).toHaveBeenCalledWith('csrf','logsreader','secret-password',17,'WindowsQA');
    expect((screen.getByLabelText('Logs password (one-time)') as HTMLInputElement).value).toBe('');
    expect(observed.textContent).toContain('not a complete job history');
    expect(screen.queryByText('Backup completed')).toBeNull();
  });
  it('shows provider access denial without inventing an empty log',async()=>{
    vi.spyOn(api,'urbackupJobDiagnostics')
      .mockRejectedValue(new ApiError(403,'urbackup_login_denied'));
    render(<BackupJobDiagnostics client={client} csrf="csrf" serviceObserved/>);
    supply();
    expect(await screen.findByText(/UrBackup denied log access/)).toBeTruthy();
    expect(screen.queryByLabelText('Observed file-backup diagnostics')).toBeNull();
  });
  it('disables diagnostics without a selected local client',()=>{
    const lookup=vi.spyOn(api,'urbackupJobDiagnostics');
    render(<BackupJobDiagnostics client={null} csrf="csrf" serviceObserved/>);
    const button=screen.getByRole('button',{name:'Read file-backup warnings'}) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(lookup).not.toHaveBeenCalled();
  });
  it('rejects a forged completed-backup response rather than displaying it',async()=>{
    vi.spyOn(api,'urbackupJobDiagnostics').mockResolvedValue({
      ...report,backup_completed:true as false
    });
    render(<BackupJobDiagnostics client={client} csrf="csrf" serviceObserved/>);
    supply();
    expect(await screen.findByText(/Job diagnostics unavailable/)).toBeTruthy();
    expect(screen.queryByLabelText('Observed file-backup diagnostics')).toBeNull();
  });
  it('clears previously reported error counts on a client change',async()=>{
    vi.spyOn(api,'urbackupJobDiagnostics').mockResolvedValue(report);
    const view=render(<BackupJobDiagnostics client={client} csrf="csrf" serviceObserved/>);
    supply();
    await screen.findByLabelText('Observed file-backup diagnostics');
    view.rerender(<BackupJobDiagnostics client={{...client,id:18,name:'Other Windows'}}
      csrf="csrf" serviceObserved/>);
    await waitFor(()=>expect(screen.queryByLabelText('Observed file-backup diagnostics')).toBeNull());
    expect((screen.getByLabelText('Logs password (one-time)') as HTMLInputElement).value).toBe('');
  });
});
