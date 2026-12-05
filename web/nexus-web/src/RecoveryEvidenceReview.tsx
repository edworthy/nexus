import { useEffect, useState } from 'react';
import type { UrBackupClientsReply, UrBackupFileHistoryReply } from './api';
import type { RestoreComparison } from './restoreComparison';
import { buildRecoveryEvidence, type RecoveryReviewState } from './recoveryEvidence';

type Client = UrBackupClientsReply['clients'][number];
type Props = {
  client: Client | null;
  history: UrBackupFileHistoryReply | null;
  comparison: RestoreComparison | null;
};

const messages: Record<RecoveryReviewState, string> = {
  choose_client: 'Select the Windows computer being tested.',
  history_missing: 'Read the selected client’s recent file-backup history first.',
  history_stale: 'The provider history is older than 30 minutes or its timestamp is invalid. Read it again.',
  provider_warning: 'UrBackup reports a backup warning or an unknown result. Inspect the provider before accepting any recovery test.',
  record_missing: 'Choose a provider-recorded file-backup entry from the recent activities.',
  comparison_missing: 'Compare the disposable original file against the separately restored copy.',
  bytes_differ: 'The chosen file contents do not match. Investigate the restore before continuing.',
  operator_confirmation_missing: 'Confirm the restore source and different destination yourself.',
  manual_review_ready: 'Local evidence and operator attestations collected. Independent backup provenance and recovery verification are still required.',
};

export default function RecoveryEvidenceReview({client,history,comparison}:Props) {
  const [recordId, setRecordId] = useState('');
  const [sourceConfirmed, setSourceConfirmed] = useState(false);
  const [destinationConfirmed, setDestinationConfirmed] = useState(false);
  const [copyState, setCopyState] = useState<'idle'|'copied'|'failed'>('idle');

  useEffect(() => {
    setRecordId('');
    setSourceConfirmed(false);
    setDestinationConfirmed(false);
    setCopyState('idle');
  },[client?.id,client?.name,history]);
  useEffect(() => {
    setSourceConfirmed(false);
    setDestinationConfirmed(false);
    setCopyState('idle');
  },[comparison]);

  const report = buildRecoveryEvidence(
    client,history,comparison,recordId===''?null:Number(recordId),
    sourceConfirmed,destinationConfirmed,Math.floor(Date.now()/1000));

  async function copyEvidence() {
    if(!client)return;
    setCopyState('idle');
    try {
      const content=JSON.stringify({
        ...buildRecoveryEvidence(client,history,comparison,
          recordId===''?null:Number(recordId),sourceConfirmed,
          destinationConfirmed,Math.floor(Date.now()/1000)),
        exported_at_epoch:Math.floor(Date.now()/1000),
      },null,2);
      await navigator.clipboard.writeText(content);
      setCopyState('copied');
    } catch {
      setCopyState('failed');
    }
  }

  return <section className="content-stack" aria-label="Manual recovery evidence review">
    <h4>Recovery test evidence</h4>
    <p className="small-muted">Bring together the provider history, a local SHA-256 comparison and your own restore observations. This is an operator review aid, never automatic backup/restore certification. No passwords or test files are stored or uploaded.</p>
    <label htmlFor="recovery-record">Provider file-backup record used for this test</label>
    <select id="recovery-record" value={recordId}
      onChange={event=>{setRecordId(event.target.value);setSourceConfirmed(false);setCopyState('idle');}}
      disabled={!client||!history?.recent_file_records.length}>
      <option value="">Choose a recent file-backup record</option>
      {history?.recent_file_records.map(record=><option key={record.record_id} value={record.record_id}>
        Record #{record.record_id} — {record.kind==='full_file'?'Full file':'Incremental file'}
      </option>)}
    </select>
    <label>
      <input type="checkbox" checked={sourceConfirmed}
        disabled={!client || !history || !recordId}
        onChange={event=>{setSourceConfirmed(event.target.checked);setCopyState('idle');}}/>
      I manually confirmed that I restored my disposable test file from the selected UrBackup backup.
    </label>
    <label>
      <input type="checkbox" checked={destinationConfirmed}
        disabled={!client || !comparison || comparison.state!=='matching_bytes'}
        onChange={event=>{setDestinationConfirmed(event.target.checked);setCopyState('idle');}}/>
      I restored into a separate folder and checked the two selected files are independent copies.
    </label>
    <div className="notice" role="status">
      <strong>Review status: {report.review_state.replaceAll('_',' ')}</strong>
      <p>{messages[report.review_state]}</p>
      <p className="small-muted">
        Provider status: {report.provider_file_status.replaceAll('_',' ')}
        {' · '}Byte comparison: {report.comparison.replaceAll('_',' ')}
        {' · '}Operator confirmation: {sourceConfirmed&&destinationConfirmed?'Both supplied':'Incomplete'}
      </p>
    </div>
    <button type="button" className="btn btn-secondary"
      onClick={()=>void copyEvidence()} disabled={!client}>Copy local evidence summary (JSON)</button>
    {copyState==='copied'&&<p role="status">Evidence summary copied locally; it is not uploaded or saved by Nexus.</p>}
    {copyState==='failed'&&<p role="alert">Clipboard access was unavailable. Use this feature on the Nexus HTTPS page.</p>}
    <p className="small-muted">The copied summary may contain the selected computer’s name and file hashes. Share it only where appropriate. Even “manual review ready” never sets <code>restore_verified</code> or <code>backup_integrity_verified</code> to true.</p>
  </section>;
}
