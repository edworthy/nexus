/** B013: assess one UrBackup observation; never infer backup or restore proof. */
export type FileClientObservation = {
  id: number;
  name: string;
  online: boolean | null;
  last_file_backup_epoch: number | null;
  file_status: 'reported_ok' | 'reported_not_ok' | 'unknown';
};

export type FirstBackupState =
  | 'not_selected' | 'snapshot_unavailable' | 'snapshot_old'
  | 'client_offline' | 'connection_unknown' | 'no_file_backup'
  | 'provider_warning' | 'provider_unknown' | 'backup_old' | 'reported_backup';

export type FirstBackupAssessment = {
  state: FirstBackupState;
  title: string;
  nextStep: string;
  lastFileBackupEpoch: number | null;
  providerReportedBackup: boolean;
  restoreVerified: false;
};

function assessment(state: FirstBackupState, title: string, nextStep: string,
                    lastFileBackupEpoch: number | null = null,
                    providerReportedBackup = false): FirstBackupAssessment {
  return { state, title, nextStep, lastFileBackupEpoch,
           providerReportedBackup, restoreVerified: false };
}

export function assessFirstFileBackup(
  client: FileClientObservation | null,
  observedEpoch: number | null,
  nowEpoch: number,
  platform: 'windows' | 'linux' = 'windows',
): FirstBackupAssessment {
  const osName = platform === 'linux' ? 'Linux' : 'Windows';
  if (!client) {
    return assessment('not_selected', 'Select your '+osName+' test computer',
      'Read the UrBackup client list and select the '+osName+' computer being tested.');
  }
  if (!Number.isSafeInteger(nowEpoch) || !Number.isSafeInteger(observedEpoch) ||
      observedEpoch === null || observedEpoch <= 0 ||
      observedEpoch > nowEpoch + 300) {
    return assessment('snapshot_unavailable', 'Status timestamp unverified',
      'Read the client status again; no recent observation can be established.');
  }
  if (nowEpoch - observedEpoch > 1800) {
    return assessment('snapshot_old', 'Client snapshot older than 30 minutes',
      'Read client status again before interpreting the backup result.');
  }
  if (client.online === false) {
    return assessment('client_offline', 'Client reported offline',
      'Start UrBackup on the '+osName+' computer and check local network discovery.');
  }
  if (client.online !== true) {
    return assessment('connection_unknown', 'Client connectivity unknown',
      'Check the '+osName+' client and read its status again.');
  }
  const backupEpoch = client.last_file_backup_epoch;
  if (backupEpoch === null) {
    return assessment('no_file_backup', 'No file backup reported yet',
      'Run a file backup in UrBackup, then read the client status again.');
  }
  if (!Number.isSafeInteger(backupEpoch) || backupEpoch < 946684800 ||
      backupEpoch > observedEpoch) {
    return assessment('provider_unknown', 'File backup timestamp unverified',
      'Inspect UrBackup history; the reported timestamp is not trustworthy.');
  }
  if (client.file_status === 'reported_not_ok') {
    return assessment('provider_warning', 'UrBackup reports a file backup problem',
      'Inspect the UrBackup backup log and correct the failure before retesting.', backupEpoch);
  }
  if (client.file_status !== 'reported_ok') {
    return assessment('provider_unknown', 'File backup result unknown',
      'Inspect the backup history in UrBackup and run a new file backup.', backupEpoch);
  }
  if (observedEpoch - backupEpoch > 7 * 86400) {
    return assessment('backup_old', 'Last reported file backup is over seven days old',
      'Run a new file backup and confirm a recent timestamp.', backupEpoch);
  }
  return assessment('reported_backup', 'UrBackup reports a recent file backup',
    'Restore a disposable test file to a different location and compare its contents.',
    backupEpoch, true);
}
