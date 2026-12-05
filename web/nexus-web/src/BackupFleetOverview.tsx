import type { UrBackupClientsReply } from './api';
import { buildBackupFleetOverview, type ClientAttention } from './backupFleetOverview';

type Props = {
  report: UrBackupClientsReply | null;
  selectedClientId: string;
  onSelectClient: (id: string) => void;
};

const categoryLabels:Record<ClientAttention,string> = {
  reported_recent:'Recent · provider reported',
  attention_needed:'Needs attention',
  unverified:'Unverified'
};
const connection = (online:boolean|null) =>
  online===true?'Online (reported)':online===false?'Offline (reported)':'Unknown';
const backupState = (state:'reported_ok'|'reported_not_ok'|'unknown') =>
  state==='reported_ok'?'Reported OK':state==='reported_not_ok'?'Reported not OK':'Unknown';
const backupTime = (epoch:number|null) =>
  epoch!==null?new Date(epoch*1000).toLocaleString('en-GB'):'Never reported';

export default function BackupFleetOverview({report,selectedClientId,onSelectClient}:Props){
  const snapshot=buildBackupFleetOverview(report,Math.floor(Date.now()/1000));
  return <section aria-label="Computer backup overview" className="content-stack">
    <h3>Computer backup overview</h3>
    {snapshot.state==='not_loaded'?<p className="small-muted">
      Read the UrBackup client status above to populate this one-time overview. No client health or backup success is inferred until a real snapshot is available.
    </p>:snapshot.state==='unavailable'?<p role="alert">
      Client status could not be trusted. No health counters or client details are displayed. Read the status again.
    </p>:<>
      <p><strong>{snapshot.clientCount} UrBackup clients reported</strong> · Last checked {new Date(snapshot.observedEpoch!*1000).toLocaleString('en-GB')}</p>
      {snapshot.state==='stale'&&<p role="status">
        This client snapshot is more than 30 minutes old. All client classifications are unverified until status is read again.
      </p>}
      <div className="settings-grid" aria-label="Backup overview counts">
        <div><small>Recent file backup (provider-reported)</small><strong>{snapshot.providerRecentCount}</strong></div>
        <div><small>Needs attention</small><strong>{snapshot.attentionCount}</strong></div>
        <div><small>Unverified</small><strong>{snapshot.unverifiedCount}</strong></div>
        <div><small>Independently verified restores</small><strong>Not checked</strong></div>
      </div>
      {snapshot.rows.length>0?
        <div className="activity-list" aria-label="UrBackup client status observations">
          {snapshot.rows.map(row=><div className="activity-row" key={row.id}>
            <div>
              <strong>{row.name}</strong>
              <small>{connection(row.online)} · File: {backupState(row.file_status)} · Image: {backupState(row.image_status)}</small>
              <small>Last file: {backupTime(row.last_file_backup_epoch)} · Last image: {backupTime(row.last_image_backup_epoch)}</small>
              <small>{categoryLabels[row.category]} — {row.reason}</small>
            </div>
            <button type="button" className="btn btn-secondary"
              aria-label={selectedClientId===String(row.id)?'Selected '+row.name:'Inspect '+row.name}
              disabled={snapshot.state!=='observed'}
              onClick={()=>onSelectClient(String(row.id))}>
              {selectedClientId===String(row.id)?'Selected':'Inspect'}
            </button>
          </div>)}
        </div>
        :<p className="small-muted">No clients were returned for this account.</p>}
      <p className="small-muted">These are status values reported by UrBackup, not independent verification of file integrity or restorability. Recent history, error logs, backups and restore evidence require separate, explicitly authorised checks for a selected client. This overview does not read those sources or automatically refresh.</p>
    </>}
  </section>;
}
