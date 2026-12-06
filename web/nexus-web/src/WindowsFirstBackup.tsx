import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, ApiError, type UrBackupClientsReply, type UrBackupStartFileReply, type UrBackupStatus, type UrBackupFileProgressReply, type UrBackupFileHistoryReply } from './api';
import { assessFirstFileBackup } from './windowsFirstBackup';
import { assessBackupNowObservation } from './backupNow';
import BackupProgressAndRestore from './BackupProgressAndRestore';
import LinuxEasyBackup from './LinuxEasyBackup';
import SafeFileRestoreWizard from './SafeFileRestoreWizard';

type Props = { clients: UrBackupClientsReply | null; server: UrBackupStatus | null;
  csrf: string; selectedClientId: string; onSelectClient: (id:string)=>void;
  platform?: 'windows' | 'linux' };

export default function WindowsFirstBackup({ clients, server, csrf, selectedClientId, onSelectClient, platform = 'windows' }: Props) {
  const isLinux = platform === 'linux';
  const platformLabel = isLinux ? 'Linux' : 'Windows';
  const startConfirmation = isLinux ? 'START LINUX FILE BACKUP' : 'START WINDOWS FILE BACKUP';
  const selectedId = selectedClientId;
  const [startUsername, setStartUsername] = useState('');
  const [startPassword, setStartPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [linuxMachineConfirmed, setLinuxMachineConfirmed] = useState(false);
  const [requesting, setRequesting] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [startResult, setStartResult] = useState<UrBackupStartFileReply | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [watchConsent,setWatchConsent] = useState(false);
  const [watching,setWatching] = useState(false);
  const [watchError,setWatchError] = useState('');
  const [latestProgress,setLatestProgress] = useState<UrBackupFileProgressReply|null>(null);
  const [latestHistory,setLatestHistory] = useState<UrBackupFileHistoryReply|null>(null);
  const [watchStartEpoch,setWatchStartEpoch] = useState<number|null>(null);
  const watcher = useRef<{user:string;pass:string;id:number;name:string;expires:number;started:number}|null>(null);
  const watchTimer = useRef<number|null>(null);
  const watchExpiry = useRef<number|null>(null);
  const watchBusy = useRef(false);
  const watchVersion = useRef(0);
  const watchSamples = useRef(0);

  function stopWatching(){
    watchVersion.current++;
    watcher.current=null;
    if(watchTimer.current!==null){window.clearInterval(watchTimer.current);watchTimer.current=null;}
    if(watchExpiry.current!==null){window.clearTimeout(watchExpiry.current);watchExpiry.current=null;}
    setWatching(false);
  }
  async function checkProgressNow(){
    const lease=watcher.current;
    if(!lease || watchBusy.current) return;
    if(Date.now()>=lease.expires){
      stopWatching();
      setWatchError('Live watch expired after three minutes. Enter the restricted credentials again to resume observation.');
      return;
    }
    const version=watchVersion.current;
    watchBusy.current=true;
    try{
      const reply=await api.urbackupFileProgress(csrf,lease.user,lease.pass,lease.id,lease.name);
      if(watchVersion.current!==version||watcher.current!==lease)return;
      const result=assessBackupNowObservation(lease.id,lease.name,lease.started,
        Math.floor(Date.now()/1000),reply,null);
      if(result.state==='unavailable')throw new Error('Progress validation failed');
      setLatestProgress(reply);
      watchSamples.current+=1;
      // No active job is not completion; independently inspect history.
      // One-time account may lack lastacts permission: surface an unknown,
      // but do not convert this into a false job failure.
      if(reply.progress_state==='none_reported'&&watchSamples.current%3===0){
        try{
          const history=await api.urbackupFileHistory(csrf,lease.user,lease.pass,lease.id,lease.name);
          if(watchVersion.current!==version||watcher.current!==lease)return;
          const observed=assessBackupNowObservation(lease.id,lease.name,lease.started,
            Math.floor(Date.now()/1000),reply,history);
          if(observed.state==='unavailable')throw new Error('History validation failed');
          setLatestHistory(history);
        }catch{
          if(watchVersion.current===version&&watcher.current===lease)
            setWatchError('Recent history could not be verified. The running job is not marked complete.');
        }
      }
    }catch{
      if(watchVersion.current===version){
        stopWatching();
        setWatchError('Live UrBackup progress unavailable. The backup may still be running; inspect the UrBackup server before retrying.');
      }
    }finally{watchBusy.current=false;}
  }

  // A new one-time login/status snapshot requires the operator to reselect
  // the computer, preventing a stale selection from silently carrying over.
  useEffect(() => {
    setStartPassword(''); setConfirmation(''); setLinuxMachineConfirmed(false);
    setAttempted(false);setWatchConsent(false);
    setStartResult(null); setStartError(null);setWatchError('');
    setLatestProgress(null);setLatestHistory(null);setWatchStartEpoch(null);
    watchVersion.current++;
    watcher.current=null;
    if(watchTimer.current!==null){window.clearInterval(watchTimer.current);watchTimer.current=null;}
    if(watchExpiry.current!==null){window.clearTimeout(watchExpiry.current);watchExpiry.current=null;}
    setWatching(false);
  }, [clients, selectedId, platform]);
  useEffect(()=>()=> {
    watcher.current=null;
    watchVersion.current++;
    if(watchTimer.current!==null)window.clearInterval(watchTimer.current);
    if(watchExpiry.current!==null)window.clearTimeout(watchExpiry.current);
  },[]);
  useEffect(()=>{
    const onHide=()=>{
      if(document.hidden && watcher.current){
        stopWatching();
        setWatchError('Live watch stopped when the tab was hidden. The backup itself continues.');
      }
    };
    document.addEventListener('visibilitychange',onHide);
    return ()=>document.removeEventListener('visibilitychange',onHide);
  },[]);

  const chosen = clients?.clients.find(client => String(client.id) === selectedId) ?? null;
  const observedEpoch = clients?.observed_epoch ?? null;
  const observation = assessFirstFileBackup(chosen, observedEpoch, Math.floor(Date.now() / 1000), platform);
  const serviceObserved = server?.package_status === 'installed' &&
    server.service_status === 'active' &&
    server.local_web_port?.status === 'reachable_unverified';

  const snapshotEpoch = clients?.observed_epoch;
  const freshSnapshot = typeof snapshotEpoch==='number' &&
    Number.isSafeInteger(snapshotEpoch) &&
    Date.now()/1000 - snapshotEpoch <= 300 &&
    Date.now()/1000 - snapshotEpoch >= -300;
  const canStart = Boolean(serviceObserved && freshSnapshot && chosen?.online === true &&
    !requesting && !attempted && startUsername.trim() && startPassword &&
    (isLinux ? linuxMachineConfirmed : confirmation === startConfirmation));

  async function submitStart(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!chosen || !serviceObserved || !freshSnapshot || chosen.online !== true ||
        requesting || attempted ||
        (isLinux ? !linuxMachineConfirmed : confirmation !== startConfirmation)) return;
    const passwordOnce = startPassword;
    setStartPassword('');setConfirmation('');setAttempted(true);
    setStartResult(null);setStartError(null);setRequesting(true);
    try {
      if (Date.now()/1000 - (clients?.observed_epoch ?? 0) > 300)
        throw new Error('Stale client status');
      const reply = await api.urbackupStartFile(
        csrf,startUsername,passwordOnce,chosen.id,chosen.name,startConfirmation);
      if(reply?.api_version!=='v1' || reply.data_simulated!==false || reply.scope!=='one_client_full_file_only' ||
         reply.source!=='urbackup_start_backup_api' || reply.client_id!==chosen.id ||
         reply.client_name!==chosen.name || reply.requested_type!=='full_file' ||
         reply.backup_completed!==false || reply.restore_verified!==false ||
         reply.credentials_stored!==false ||
         !['accepted_unverified','rejected','outcome_unknown'].includes(reply.request_state)){
        throw new Error('Invalid backup request acknowledgement');
      }
      setStartResult(reply);
      if(reply.request_state==='accepted_unverified'&&watchConsent){
        const started=Math.floor(Date.now()/1000);
        const lease={user:startUsername,pass:passwordOnce,id:chosen.id,name:chosen.name,
          started,expires:Date.now()+180000};
        watcher.current=lease;
        watchSamples.current=0;
        setWatchStartEpoch(started);setLatestProgress(null);setLatestHistory(null);
        setWatching(true);setWatchError('');
        void checkProgressNow();
        watchTimer.current=window.setInterval(()=>{void checkProgressNow();},15000);
        watchExpiry.current=window.setTimeout(()=>{
          stopWatching();
          setWatchError('Live watch expired after three minutes. Backup may continue in UrBackup.');
        },180000);
      }
    } catch (error) {
      setStartError(error instanceof ApiError && error.status===429
        ? 'Backup-start cooldown active. Read client status again before retrying.'
        : error instanceof ApiError && error.status===409
          ? 'UrBackup rejected the start request. Check account permissions and the selected computer.'
          : error instanceof ApiError && error.status===403
          ? 'UrBackup denied the request. Verify the account has status and start_backup permission.'
          : 'Start result unavailable. The request may have reached UrBackup: check its status before attempting again.');
    } finally {setRequesting(false);}
  }

  return <section className="content-stack" aria-label={platformLabel+' first file backup'}>
    <h3>{platformLabel} first file backup</h3>
    <p className="small-muted">A guided first test for one {platformLabel} computer. Nexus reads UrBackup status and can request one explicitly authorised full file backup; it does not install clients, access backup data or claim a successful restore.</p>
    {isLinux ? <LinuxEasyBackup server={server} clients={clients} client={chosen}/> : <ol>
      <li>On the Nexus server, set a dedicated backup destination in UrBackup and secure its administrator account. Nexus has not verified your repository.</li>
      <li>Install the <a href="https://www.urbackup.org/download.html" target="_blank" rel="noopener noreferrer">official Windows UrBackup client</a> on a test computer on the same private LAN.</li>
      <li>Select a folder containing a disposable test file in the Windows client, then allow UrBackup to discover it.</li>
      <li>Start a file backup using UrBackup's interface or the confirmed start form below. Use <strong>Read backup client status</strong> above to inspect a fresh one-time observation.</li>
      <li>After a file backup is reported, independently restore the disposable file to a different folder and compare its contents. Do not overwrite the original.</li>
    </ol>}
    <p className="small-muted">{serviceObserved
      ? 'The local package, service and web-port connection were observed. Backup storage and client identity are still unverified.'
      : 'Local UrBackup availability is not confirmed. Inspect its service, admin login and destination before testing.'}</p>
    <label htmlFor="first-backup-client">Choose your {platformLabel} test computer (operator selected)</label>
    <select id="first-backup-client" value={selectedId}
      onChange={event => onSelectClient(event.target.value)}
      disabled={!clients?.clients.length}>
      <option value="">Select a client from the latest UrBackup status</option>
      {clients?.clients.map(client => <option key={client.id} value={String(client.id)}>{client.name}</option>)}
    </select>
    <div className="notice" role="status" aria-live="polite">
      <div>
        <strong>{observation.title}</strong>
        <p>{observation.nextStep}</p>
        {observation.lastFileBackupEpoch !== null &&
          <p className="small-muted">Last reported file backup: {new Date(observation.lastFileBackupEpoch * 1000).toLocaleString('en-GB')}</p>}
      </div>
    </div>
    <div className="backup-review" id="nexus-backup-now" aria-label="Backup now">
      <h4>Back Up Now · {platformLabel} full-file backup</h4>
      <p className="small-muted">Start one explicitly confirmed full-file backup of the selected computer. This uses UrBackup's existing backup engine, not an independent Nexus data copy.</p>
      <p className="small-muted">Only for a computer you own or administer. Use a restricted UrBackup account with <code>status</code> and <code>start_backup</code> permissions. For optional monitoring it also needs <code>progress</code> and <code>lastacts</code>. The password is never sent to Nexus storage.</p>
      {isLinux && <label>
        <input type="checkbox" checked={linuxMachineConfirmed}
          disabled={!chosen || chosen.online !== true}
          onChange={event=>setLinuxMachineConfirmed(event.target.checked)}/>
        I confirm this is my Linux machine and authorise one full file-backup request.
      </label>}
      <form onSubmit={event=>void submitStart(event)} aria-label={'Confirmed '+platformLabel+' file backup start'}>
        <label htmlFor="urbackup-start-user">UrBackup backup-start account</label>
        <input id="urbackup-start-user" required autoComplete="off" maxLength={64}
          value={startUsername} onChange={event=>setStartUsername(event.target.value)}/>
        <label htmlFor="urbackup-start-password">Backup-start password (one-time)</label>
        <input id="urbackup-start-password" type="password" required autoComplete="off"
          value={startPassword} onChange={event=>setStartPassword(event.target.value)}/>
        {!isLinux && <>
          <label htmlFor="urbackup-start-confirm">Type {startConfirmation} to confirm</label>
          <input id="urbackup-start-confirm" required autoComplete="off"
            value={confirmation} onChange={event=>setConfirmation(event.target.value)}/>
        </>}
        <label>
          <input type="checkbox" checked={watchConsent} disabled={requesting||attempted}
            onChange={event=>setWatchConsent(event.target.checked)}/>
          Watch live progress for three minutes after starting (one-time credentials retained only in this browser tab during that window).
        </label>
        <button type="submit" className="btn btn-primary" disabled={!canStart}>
          {requesting?'Sending request…':isLinux?'Start first Linux backup':'Request full file backup'}
        </button>
      </form>
      {startResult && <p role="status">{startResult.request_state==='accepted_unverified'
        ? 'UrBackup accepted the full-file backup request. Completion and restore remain unverified. Read client status again to check progress.'
        : startResult.request_state==='outcome_unknown'
          ? 'The provider response was uncertain. The request may have started; inspect UrBackup before retrying.'
          : 'UrBackup rejected the start request. No successful backup is claimed.'}</p>}
      {startError && <p role="alert">{startError}</p>}
      {watchStartEpoch!==null&&startResult?.request_state==='accepted_unverified'&&
        <section role="region" aria-label="Live backup monitoring">
          <h5>Live backup status · provider reported</h5>
          {(()=>{
            const status=assessBackupNowObservation(chosen?.id??0,chosen?.name??'',
              watchStartEpoch,Math.floor(Date.now()/1000),latestProgress,latestHistory);
            return <div role="status">
              <strong>{status.text}</strong>
              {status.percent!==null&&<p>Progress reported: {status.percent.toFixed(1)}%</p>}
              <p className="small-muted">Backup integrity independently verified: No. Restore verified: No.</p>
            </div>;
          })()}
          {watching&&<div className="row">
            <button type="button" className="btn btn-secondary"
              onClick={()=>{void checkProgressNow();}}>Refresh backup progress</button>
            <button type="button" className="btn btn-secondary"
              onClick={()=>stopWatching()}>Stop watching (backup continues)</button>
          </div>}
          {!watching&&<p className="small-muted">Monitoring stopped. This does not stop or cancel a backup job.</p>}
        </section>}
      {watchError&&<p role="alert">{watchError}</p>}
      {attempted && <p className="small-muted">For another attempt, refresh the one-time client list above. Nexus also limits repeat requests on the server.</p>}
      <p className="small-muted">A request is not proof of a completed backup. Restore a disposable file to a different folder and compare contents before accepting the workflow. Subsequent backups are scheduled by UrBackup if configured and connected, not by repeatedly pressing Start here.</p>
    </div>
    <SafeFileRestoreWizard client={chosen} platform={platform} serviceObserved={serviceObserved} csrf={csrf}/>
    {isLinux ?
      <details className="backup-review">
        <summary>Advanced: backup progress, history, errors and restore checks</summary>
        <BackupProgressAndRestore key={platform+':'+(chosen?String(chosen.id)+':'+chosen.name+':'+String(observedEpoch):'none')}
          platform={platform} client={chosen} csrf={csrf} serviceObserved={serviceObserved}/>
      </details> :
      <BackupProgressAndRestore key={platform+':'+(chosen?String(chosen.id)+':'+chosen.name+':'+String(observedEpoch):'none')}
        platform={platform} client={chosen} csrf={csrf} serviceObserved={serviceObserved}/>}
    <p className="small-muted">Nexus cannot determine the client's operating system from this filtered status. Select only the {platformLabel} machine you are testing. All states are UrBackup-reported observations; no independent backup or restore verification is recorded.</p>
  </section>;
}
