import { useEffect, useState, type FormEvent } from 'react';
import { api, ApiError, type UrBackupClientsReply, type UrBackupJobDiagnosticReply } from './api';

type Client = UrBackupClientsReply['clients'][number];
type Props = {client:Client|null;csrf:string;serviceObserved:boolean;platform?:'windows'|'linux'};

export default function BackupJobDiagnostics({client,csrf,serviceObserved,platform='windows'}:Props){
  const [account,setAccount]=useState('');
  const [password,setPassword]=useState('');
  const [busy,setBusy]=useState(false);
  const [report,setReport]=useState<UrBackupJobDiagnosticReply|null>(null);
  const [error,setError]=useState<string|null>(null);

  useEffect(()=>{setPassword('');setReport(null);setError(null);},
    [client?.id,client?.name]);

  async function inspect(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!client||!serviceObserved||busy||!account.trim()||!password)return;
    const oneTimePassword=password;
    setPassword('');setReport(null);setError(null);setBusy(true);
    try{
      const observed=await api.urbackupJobDiagnostics(csrf,account,
        oneTimePassword,client.id,client.name);
      const valid=observed?.api_version==='v1' &&
        observed.source==='urbackup_authenticated_logs_list' &&
        observed.scope==='selected_client_file_job_log_counts_only' &&
        observed.data_simulated===false &&
        observed.client_id===client.id && observed.client_name===client.name &&
        Number.isSafeInteger(observed.observed_epoch) &&
        observed.observed_epoch>946684800 &&
        observed.observed_epoch<=Date.now()/1000+86400 &&
        observed.log_window_limited===true &&
        observed.raw_messages_read===false &&
        observed.raw_paths_included===false &&
        observed.credentials_stored===false &&
        observed.backup_completed===false &&
        observed.restore_verified===false &&
        ['warnings_observed','no_matching_warnings_in_window'].includes(observed.diagnostic_state) &&
        Array.isArray(observed.job_warnings) && observed.job_warnings.length<=20 &&
        (observed.job_warnings.length===0)===(observed.diagnostic_state==='no_matching_warnings_in_window') &&
        observed.job_warnings.every(job=>
          Number.isSafeInteger(job.job_log_id) && job.job_log_id>0 &&
          ['full_file','incremental_file'].includes(job.kind) &&
          Number.isSafeInteger(job.errors)&&job.errors>=0&&job.errors<=1000000 &&
          Number.isSafeInteger(job.warnings)&&job.warnings>=0&&job.warnings<=1000000 &&
          (job.errors>0||job.warnings>0) &&
          job.severity===(job.errors>0?'errors_reported':'warnings_reported') &&
          job.raw_messages_read===false && job.backup_completed===false &&
          job.restore_verified===false);
      if(!valid)throw new Error('Invalid diagnostic payload');
      setReport(observed);
    }catch(cause){
      setError(cause instanceof ApiError && cause.status===403
        ? 'UrBackup denied log access. Use a restricted account with status and logs permission.'
        : 'Job diagnostics unavailable. No successful backup or empty log is inferred.');
    }finally{setBusy(false);}
  }

  return <section aria-label={(platform==='linux'?'Linux':'Windows')+' file-backup diagnostics'} className="content-stack">
    <h4>File-backup warnings and errors</h4>
    <p className="small-muted">One-time metadata-only report from UrBackup. Use a dedicated account with <code>status</code> and <code>logs</code> permissions. Nexus reads only warning/error counts; it never requests raw log messages, files or backup paths.</p>
    <form onSubmit={event=>void inspect(event)} aria-label="Read file-backup error counts">
      <label htmlFor="diagnostic-account">UrBackup logs account</label>
      <input id="diagnostic-account" required maxLength={64} autoComplete="off"
        value={account} onChange={event=>setAccount(event.target.value)}/>
      <label htmlFor="diagnostic-password">Logs password (one-time)</label>
      <input id="diagnostic-password" type="password" required autoComplete="off"
        value={password} onChange={event=>setPassword(event.target.value)}/>
      <button type="submit" className="btn btn-secondary"
        disabled={!client||!serviceObserved||busy||!account.trim()||!password}>
        {busy?'Reading diagnostic counts…':'Read file-backup warnings'}
      </button>
    </form>
    {error&&<p role="alert">{error}</p>}
    {report&&<div role="status" aria-live="polite" aria-label="Observed file-backup diagnostics">
      <strong>{report.job_warnings.length===0
        ? 'No matching warning/error records in limited log window'
        : report.job_warnings.length+' selected-client file job(s) with warnings or errors'}</strong>
      {report.job_warnings.map(job=><div className="activity-row" key={job.job_log_id}>
        <div><strong>Job log #{job.job_log_id} · {job.kind==='full_file'?'Full file':'Incremental file'}</strong>
          <small>{job.errors} error(s) · {job.warnings} warning(s)</small>
          <small>{job.severity==='errors_reported'
            ? 'UrBackup recorded errors. Inspect its own Logs page before retrying.'
            : 'UrBackup recorded warnings. Inspect its own Logs page for details.'}</small>
        </div>
      </div>)}
      <p className="small-muted">This is only UrBackup's recent warning/error log list, not a complete job history. Missing log entries do not prove success. Full diagnostic messages must be reviewed in UrBackup by an authorised operator; backup completion and restore remain unverified.</p>
    </div>}
  </section>;
}
