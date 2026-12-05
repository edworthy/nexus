import { useEffect, useState, type FormEvent } from 'react';
import { api, ApiError, type UrBackupClientsReply, type UrBackupFileProgressReply, type UrBackupFileHistoryReply } from './api';
import { compareRestoredFiles, type RestoreComparison } from './restoreComparison';
import BackupHistoryPanel from './BackupHistoryPanel';
import BackupJobDiagnostics from './BackupJobDiagnostics';
import RecoveryEvidenceReview from './RecoveryEvidenceReview';

type Client = UrBackupClientsReply['clients'][number];
type Props = { client: Client | null; csrf: string; serviceObserved: boolean; platform?: 'windows' | 'linux' };

export default function BackupProgressAndRestore({ client, csrf, serviceObserved, platform = 'windows' }: Props) {
  const platformLabel = platform === 'linux' ? 'Linux' : 'Windows';
  const [account, setAccount] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<UrBackupFileProgressReply | null>(null);
  const [progressError, setProgressError] = useState<string | null>(null);
  const [original, setOriginal] = useState<File | null>(null);
  const [restored, setRestored] = useState<File | null>(null);
  const [checking, setChecking] = useState(false);
  const [comparison, setComparison] = useState<RestoreComparison | null>(null);
  const [history, setHistory] = useState<UrBackupFileHistoryReply | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  useEffect(() => {
    setPassword('');setProgress(null);setProgressError(null);
    setOriginal(null);setRestored(null);setComparison(null);setCompareError(null);
    setHistory(null);
  }, [client?.id, client?.name]);

  async function readProgress(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!client || !serviceObserved || busy || !password || !account.trim()) return;
    const oneTimePassword = password;
    setPassword('');setProgress(null);setProgressError(null);setBusy(true);
    try {
      const reply = await api.urbackupFileProgress(
        csrf,account,oneTimePassword,client.id,client.name);
      const valid = reply?.api_version==='v1' &&
        reply.source==='urbackup_authenticated_progress_api' &&
        reply.scope==='selected_client_file_actions_only' &&
        reply.data_simulated===false && reply.client_id===client.id &&
        reply.client_name===client.name && reply.backup_completed===false &&
        reply.restore_verified===false && reply.credentials_stored===false &&
        ['active_file_actions','none_reported'].includes(reply.progress_state) &&
        Array.isArray(reply.actions) && reply.actions.length<=128 &&
        (reply.progress_state==='active_file_actions')===(reply.actions.length>0) &&
        reply.actions.every(action=>Number.isSafeInteger(action.action_id) &&
          action.action_id>=0 && ['full_file','incremental_file'].includes(action.kind) &&
          (action.percent===null || (typeof action.percent==='number' &&
            Number.isFinite(action.percent) && action.percent>=0 && action.percent<=100)));
      if (!valid) throw new Error('Invalid progress data');
      setProgress(reply);
    } catch (error) {
      setProgressError(error instanceof ApiError && error.status===403
        ? 'UrBackup denied access. Use an account with status and progress permissions.'
        : 'Backup progress unavailable. No active or completed backup can be inferred.');
    } finally {setBusy(false);}
  }

  async function verifyBytes(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!client || !original || !restored || checking) return;
    setComparison(null);setCompareError(null);setChecking(true);
    try {
      setComparison(await compareRestoredFiles(original,restored));
    } catch {
      setCompareError('Could not compare these files locally. Use two distinct disposable files of 1 byte to 16 MiB over HTTPS.');
    } finally {setChecking(false);}
  }

  return <div className="content-stack" aria-label="Backup progress and restore check">
    <h4>Live backup action snapshot</h4>
    <p className="small-muted">Optional, read-only one-time check. Use a separate UrBackup account with <code>status</code> and <code>progress</code> permissions. No automatic polling and no passwords stored.</p>
    <form onSubmit={event=>void readProgress(event)} aria-label={'Read '+platformLabel+' backup progress'}>
      <label htmlFor="progress-account">UrBackup progress account</label>
      <input id="progress-account" required autoComplete="off" maxLength={64}
        value={account} onChange={event=>setAccount(event.target.value)}/>
      <label htmlFor="progress-password">Progress password (one-time)</label>
      <input id="progress-password" required type="password" autoComplete="off"
        value={password} onChange={event=>setPassword(event.target.value)}/>
      <button type="submit" className="btn btn-secondary"
        disabled={!client||!serviceObserved||busy||!account.trim()||!password}>
        {busy?'Reading progress…':'Read file-backup progress'}
      </button>
    </form>
    {progressError&&<p role="alert">{progressError}</p>}
    {progress&&<div role="status" aria-live="polite">
      <strong>{progress.progress_state==='none_reported'
        ? 'No active file-backup action reported'
        : progress.actions.length+' active file-backup action(s) reported'}</strong>
      {progress.actions.map(action=><p key={action.action_id}>
        {action.kind==='full_file'?'Full file':'Incremental file'} backup:
        {' '}{action.percent===null?'progress unknown':action.percent.toFixed(1)+'% reported'}
      </p>)}
      <p className="small-muted">A reported 100% or disappearing action is not proof the backup completed. Re-read the last file backup status and inspect UrBackup history.</p>
    </div>}

    <BackupHistoryPanel client={client} csrf={csrf} serviceObserved={serviceObserved} platform={platform}
      onHistoryObserved={setHistory}/>
    <BackupJobDiagnostics client={client} csrf={csrf} serviceObserved={serviceObserved} platform={platform}/>
    <h4>Compare a {platformLabel} test-file restore</h4>
    <p className="small-muted">After restoring a disposable test file to a different folder using UrBackup, choose the original and restored copies here. Their SHA-256 hashes are calculated locally in your browser; neither file is uploaded to Nexus. Limit: 16 MiB per file.</p>
    <form onSubmit={event=>void verifyBytes(event)} aria-label="Compare original and restored test files">
      <label htmlFor="restore-source-file">Original disposable test file</label>
      <input id="restore-source-file" type="file" disabled={!client}
        onChange={event=>{setOriginal(event.target.files?.[0]??null);setComparison(null);}}/>
      <label htmlFor="restore-copy-file">Restored copy (different folder)</label>
      <input id="restore-copy-file" type="file" disabled={!client}
        onChange={event=>{setRestored(event.target.files?.[0]??null);setComparison(null);}}/>
      <button className="btn btn-secondary" type="submit"
        disabled={!client||!original||!restored||checking}>
        {checking?'Comparing locally…':'Compare SHA-256'}
      </button>
    </form>
    {compareError&&<p role="alert">{compareError}</p>}
    {comparison&&<div role="status" aria-live="polite">
      <strong>{comparison.state==='matching_bytes'
        ? 'Local file bytes match'
        : 'Files differ: restore check not passed'}</strong>
      {comparison.sourceSha256&&<p className="small-muted">Original SHA-256: <code>{comparison.sourceSha256}</code></p>}
      {comparison.restoredSha256&&<p className="small-muted">Restored SHA-256: <code>{comparison.restoredSha256}</code></p>}
      <p className="small-muted">Matching bytes show only that the two selected files have identical contents. Nexus cannot establish that the restored copy originated from the selected UrBackup backup. No restore-verification status is stored or reported.</p>
    </div>}
    <RecoveryEvidenceReview client={client} history={history} comparison={comparison}/>
  </div>;
}
