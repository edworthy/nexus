import { describe, it, expect } from 'vitest';
import { assessFirstFileBackup, type FileClientObservation } from '../src/windowsFirstBackup';

const now = 1796497200;
const good: FileClientObservation = {
  id: 11, name: 'Win11 Test', online: true,
  last_file_backup_epoch: now - 300, file_status: 'reported_ok'
};
const check = (client: FileClientObservation | null, observed = now, current = now) =>
  assessFirstFileBackup(client, observed, current);

describe('B013 first Windows file-backup status assessment', () => {
  it('requires a real client selection and a recent API snapshot', () => {
    expect(check(null).state).toBe('not_selected');
    expect(check(good, null as unknown as number).state).toBe('snapshot_unavailable');
    expect(check(good, now - 1900).state).toBe('snapshot_old');
    expect(check(good, now + 600).state).toBe('snapshot_unavailable');
  });

  it('never infers a completed file backup from online status alone', () => {
    expect(check({ ...good, last_file_backup_epoch: null }).state).toBe('no_file_backup');
    expect(check({ ...good, last_file_backup_epoch: null }).providerReportedBackup).toBe(false);
    expect(check({ ...good, online: false }).state).toBe('client_offline');
    expect(check({ ...good, online: null }).state).toBe('connection_unknown');
  });

  it('does not greenlight provider errors, unknown status or old data', () => {
    expect(check({ ...good, file_status: 'reported_not_ok' }).state).toBe('provider_warning');
    expect(check({ ...good, file_status: 'unknown' }).state).toBe('provider_unknown');
    expect(check({ ...good, last_file_backup_epoch: now - 9 * 86400 }).state).toBe('backup_old');
    expect(check({ ...good, last_file_backup_epoch: now + 600 }).state).toBe('provider_unknown');
  });

  it('reports the upstream result but never independently verifies restore', () => {
    const observed = check(good);
    expect(observed.state).toBe('reported_backup');
    expect(observed.providerReportedBackup).toBe(true);
    expect(observed.lastFileBackupEpoch).toBe(now - 300);
    expect(observed.restoreVerified).toBe(false);
    expect(observed.nextStep).toMatch(/Restore a disposable test file/);
  });
});
