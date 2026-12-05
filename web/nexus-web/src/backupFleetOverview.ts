import type { UrBackupClientsReply } from './api';

export type OverviewState = 'not_loaded' | 'unavailable' | 'stale' | 'observed';
export type ClientAttention = 'reported_recent' | 'attention_needed' | 'unverified';

export type ClientOverviewRow = {
  id: number;
  name: string;
  online: boolean | null;
  file_status: 'reported_ok'|'reported_not_ok'|'unknown';
  image_status: 'reported_ok'|'reported_not_ok'|'unknown';
  last_file_backup_epoch: number | null;
  last_image_backup_epoch: number | null;
  category: ClientAttention;
  reason: string;
};

export type BackupFleetSnapshot = {
  state: OverviewState;
  observedEpoch: number | null;
  clientCount: number | null;
  providerRecentCount: number | null;
  attentionCount: number | null;
  unverifiedCount: number | null;
  rows: ClientOverviewRow[];
  providerReportedOnly: true;
  backupIntegrityVerified: false;
  restoreVerified: false;
  historyAndLogsIncluded: false;
};

const empty = (state: OverviewState): BackupFleetSnapshot => ({
  state, observedEpoch:null, clientCount:null, providerRecentCount:null,
  attentionCount:null, unverifiedCount:null, rows:[],
  providerReportedOnly:true,backupIntegrityVerified:false,restoreVerified:false,
  historyAndLogsIncluded:false,
});

function validTimestamp(value: number | null, observedAt: number): boolean {
  return value === null ||
    (Number.isSafeInteger(value) && value >= 946684800 &&
     value <= observedAt + 300);
}

function classify(row: UrBackupClientsReply['clients'][number],
                  observedAt: number, stale: boolean): Pick<ClientOverviewRow,'category'|'reason'> {
  if(stale) return {category:'unverified',reason:'Snapshot outdated; read status again'};
  if(row.online === false) return {category:'attention_needed',reason:'Client reported offline'};
  if(row.file_status === 'reported_not_ok')
    return {category:'attention_needed',reason:'UrBackup reports a file-backup problem'};
  if(row.last_file_backup_epoch === null)
    return {category:'attention_needed',reason:'No file backup timestamp reported'};
  if(observedAt - row.last_file_backup_epoch > 7 * 86400)
    return {category:'attention_needed',reason:'Last reported file backup is over seven days old'};
  if(row.online !== true || row.file_status !== 'reported_ok')
    return {category:'unverified',reason:'Client connectivity or file-backup result unknown'};
  if(row.last_file_backup_epoch > observedAt)
    return {category:'unverified',reason:'Provider backup time is after the status snapshot'};
  return {category:'reported_recent',reason:'UrBackup reports a recent file backup; restore not verified'};
}

/** One-shot UrBackup evidence. Never implies current health after snapshot expiry. */
export function buildBackupFleetOverview(
  report: UrBackupClientsReply | null,
  nowEpoch: number,
): BackupFleetSnapshot {
  if(report === null) return empty('not_loaded');
  if(!report || report.api_version !== 'v1' ||
     report.source !== 'urbackup_authenticated_status_api' ||
     report.scope !== 'local_urbackup_status_only' ||
     report.data_simulated !== false ||
     report.authenticated !== true || report.credentials_stored !== false ||
     report.client_ips_included !== false || report.restore_verified !== false ||
     report.privileged_actions !== false ||
     !Array.isArray(report.clients) || report.clients.length > 128 ||
     report.client_count !== report.clients.length ||
     !Number.isSafeInteger(report.observed_epoch) ||
     report.observed_epoch < 946684800 ||
     !Number.isSafeInteger(nowEpoch) || nowEpoch < 946684800 ||
     report.observed_epoch > nowEpoch + 300) return empty('unavailable');

  const observedAt = report.observed_epoch;
  const seen = new Set<number>();
  for(const client of report.clients){
    if(!client || !Number.isSafeInteger(client.id) || client.id <= 0 ||
       seen.has(client.id) ||
       typeof client.name !== 'string' ||
       client.name.length < 1 || client.name.length > 100 ||
       [...client.name].some(char=>char.charCodeAt(0)<32||char.charCodeAt(0)===127) ||
       (client.online !== true && client.online !== false && client.online !== null) ||
       !['reported_ok','reported_not_ok','unknown'].includes(client.file_status) ||
       !['reported_ok','reported_not_ok','unknown'].includes(client.image_status) ||
       !validTimestamp(client.last_file_backup_epoch,observedAt) ||
       !validTimestamp(client.last_image_backup_epoch,observedAt))
      return empty('unavailable');
    seen.add(client.id);
  }

  const stale = nowEpoch - observedAt > 1800;
  const rows: ClientOverviewRow[] = report.clients.map(client=>({
    id:client.id, name:client.name, online:client.online,
    file_status:client.file_status, image_status:client.image_status,
    last_file_backup_epoch:client.last_file_backup_epoch,
    last_image_backup_epoch:client.last_image_backup_epoch,
    ...classify(client,observedAt,stale)
  }));
  return {
    state:stale?'stale':'observed',
    observedEpoch:observedAt,
    clientCount:rows.length,
    providerRecentCount:rows.filter(x=>x.category==='reported_recent').length,
    attentionCount:rows.filter(x=>x.category==='attention_needed').length,
    unverifiedCount:rows.filter(x=>x.category==='unverified').length,
    rows,
    providerReportedOnly:true,backupIntegrityVerified:false,
    restoreVerified:false,historyAndLogsIncluded:false,
  };
}
