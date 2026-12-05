import { useEffect, useState, type FormEvent } from 'react';
import { api, ApiError, type UrBackupClientsReply, type UrBackupFileHistoryReply } from './api';

type Client = UrBackupClientsReply['clients'][number];
type Props = { client: Client | null; csrf: string; serviceObserved: boolean; platform?: 'windows' | 'linux'; onHistoryObserved: (history: UrBackupFileHistoryReply | null) => void };

const warningText: Record<UrBackupFileHistoryReply['warning_codes'][number], string> = {
  client_offline: 'UrBackup reports this client offline.',
  no_file_backup_reported: 'No file backup timestamp has been reported for this client.',
  last_file_backup_old: 'Last file backup is more than seven days old.',
  provider_file_warning: 'UrBackup reports a problem with the latest file backup.',
  file_result_unknown: 'UrBackup has not supplied a known file-backup result.',
  provider_issues_nonzero: 'UrBackup reports a nonzero file-backup issue count.',
  no_recent_file_activity_in_window: 'No file records for this client appear in the limited recent-activity window.'
};

export default function BackupHistoryPanel({ client, csrf, serviceObserved, onHistoryObserved, platform = 'windows' }: Props) {
  const [account, setAccount] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<UrBackupFileHistoryReply | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPassword('');
    setHistory(null);
    onHistoryObserved(null);
    setError(null);
  }, [client?.id, client?.name, onHistoryObserved]);

  async function loadHistory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!client || !serviceObserved || busy || !account.trim() || !password) return;
    const passwordOnce = password;
    setPassword('');
    setHistory(null);
    onHistoryObserved(null);
    setError(null);
    setBusy(true);
    try {
      const observation = await api.urbackupFileHistory(
        csrf, account, passwordOnce, client.id, client.name);
      const valid = observation?.api_version === 'v1' &&
        observation.source === 'urbackup_status_and_lastacts' &&
        observation.scope === 'selected_client_recent_file_activity_only' &&
        observation.data_simulated === false &&
        observation.client_id === client.id && observation.client_name === client.name &&
        Number.isSafeInteger(observation.observed_epoch) &&
        observation.observed_epoch > 946684800 &&
        observation.observed_epoch <= Date.now()/1000+86400 &&
        (observation.client_online===null || typeof observation.client_online==='boolean') &&
        (observation.last_file_backup_epoch===null ||
          (Number.isSafeInteger(observation.last_file_backup_epoch) &&
           observation.last_file_backup_epoch>=946684800 &&
           observation.last_file_backup_epoch<=observation.observed_epoch+86400)) &&
        ['reported_ok', 'reported_not_ok', 'unknown'].includes(observation.last_file_status) &&
        (observation.last_file_issue_count === null ||
          (Number.isSafeInteger(observation.last_file_issue_count) &&
          observation.last_file_issue_count >= 0 && observation.last_file_issue_count <= 1000000)) &&
        observation.activity_window_limited === true &&
        observation.backup_integrity_verified === false &&
        observation.restore_verified === false &&
        observation.credentials_stored === false &&
        Array.isArray(observation.warning_codes) &&
        observation.warning_codes.every(code=>Object.hasOwn(warningText,code)) &&
        Array.isArray(observation.recent_file_records) &&
        observation.recent_file_records.length <= 20 &&
        observation.recent_file_records.every(record =>
          Number.isSafeInteger(record.record_id) && record.record_id > 0 &&
          ['full_file','incremental_file'].includes(record.kind) &&
          record.result === 'provider_recorded' && record.restore_verified === false &&
          (record.size_bytes === null || (Number.isSafeInteger(record.size_bytes) && record.size_bytes >= 0)) &&
          (record.duration_seconds === null ||
             (Number.isSafeInteger(record.duration_seconds) && record.duration_seconds >= 0)));
      if(!valid) throw new Error('Invalid provider activity response');
      setHistory(observation);
      onHistoryObserved(observation);
    } catch (cause) {
      onHistoryObserved(null);
      setError(cause instanceof ApiError && cause.status === 403
        ? 'UrBackup did not authorise the history request. Use an account with status and lastacts permission.'
        : 'Recent backup history unavailable. No empty history or successful backup is inferred.');
    } finally {setBusy(false);}
  }

  return <div className="content-stack" aria-label={(platform === 'linux' ? 'Recent Linux' : 'Recent Windows')+' backup history'}>
    <h4>Recent file-backup records and warnings</h4>
    <p className="small-muted">A one-time read of UrBackup's recent activities for the selected client. Use an account with <code>status</code> and <code>lastacts</code> permission; this does not need <code>browse_backups</code> or give Nexus access to saved files. No automatic polling or saved password.</p>
    <form onSubmit={event=>void loadHistory(event)} aria-label={(platform === 'linux' ? 'Read Linux' : 'Read Windows')+' backup history'}>
      <label htmlFor="history-account">UrBackup history account</label>
      <input id="history-account" required autoComplete="off" maxLength={64}
        value={account} onChange={event=>setAccount(event.target.value)}/>
      <label htmlFor="history-password">History password (one-time)</label>
      <input id="history-password" required type="password" autoComplete="off"
        value={password} onChange={event=>setPassword(event.target.value)}/>
      <button type="submit" className="btn btn-secondary"
        disabled={!client || !serviceObserved || busy || !account.trim() || !password}>
        {busy?'Reading history…':'Read recent file-backup history'}
      </button>
    </form>
    {error && <p role="alert">{error}</p>}
    {history && <section aria-label="Observed file-backup history" aria-live="polite">
      <p><strong>Latest file-backup status:</strong> {history.last_file_status === 'reported_ok'
        ? 'UrBackup reports OK (not independently verified)'
        : history.last_file_status === 'reported_not_ok'
          ? 'UrBackup reports a problem'
          : 'Unverified / unknown'}</p>
      <p className="small-muted">Last reported file backup: {history.last_file_backup_epoch
        ? new Date(history.last_file_backup_epoch*1000).toLocaleString('en-GB') : 'Not reported'}
        {' · '}Provider issue count: {history.last_file_issue_count ?? 'Not reported'}</p>
      {history.warning_codes.length>0 &&
        <div aria-label="Backup warning indicators">
          {history.warning_codes.map(code=><p key={code}>{warningText[code]}</p>)}
        </div>}
      {history.recent_file_records.length>0 ?
        <div className="activity-list" aria-label="Recent file backup records">
          {history.recent_file_records.map(record=><div className="activity-row" key={record.record_id}>
            <div>
              <strong>Record #{record.record_id} · {record.kind === 'full_file'?'Full file':'Incremental file'}</strong>
              <small>Size: {record.size_bytes === null ? 'Not reported' : (record.size_bytes/1048576).toFixed(1)+' MiB'}
                {' · '}Duration: {record.duration_seconds === null ? 'Not reported' : Math.round(record.duration_seconds/60)+' min'}</small>
              <small>Recorded by UrBackup. File integrity and recovery remain unverified.</small>
            </div>
          </div>)}
        </div>
        : <p>No matching file-backup records were returned within the limited provider window.</p>}
      <p className="small-muted">UrBackup returns only a limited recent-activity window, not a complete or paged backup history. No recorded entry, reported OK flag, or progress value proves that a file can be restored. For failures, inspect logs in UrBackup using an appropriately authorised account.</p>
    </section>}
  </div>;
}
