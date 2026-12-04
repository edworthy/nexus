import { describe, it, expect } from 'vitest';
import { reviewObservedTarget } from '../src/backupReview';
import type { BackupTargets } from '../src/api';

const base: BackupTargets = {
  api_version: 'v1', source: 'linux_mountinfo_statvfs_read_only',
  scope: 'nexus_host_local_mounts', sampled_at: '2026-12-04T15:11:00Z',
  data_simulated: false, status: 'available', candidate_count: 1,
  repository_status: 'not_configured', smb_status: 'not_configured',
  privileged_actions: false, note: 'Not an approved destination',
  mounts: [
    { mountpoint: '/srv/backups', filesystem: 'ext4', device: '8:2',
      capacity_bytes: 800 * 1024 ** 3, available_bytes: 220 * 1024 ** 3,
      status: 'candidate_unverified', reasons: [],
      mount_scope: 'nexus_core_process_namespace',
      eligible_for_automated_backup: false, operator_must_verify_independent_disk: true }
  ]
};

describe('B011 read-only Glass backup destination review', () => {
  it('never claims that a review is an approval, write or independent-disk proof', () => {
    const review = reviewObservedTarget(base, '/srv/backups', '100');
    expect(review.status).toBe('review_required');
    expect(review.warnings).toEqual([]);
    expect(review.observedAvailableBytes).toBe(220 * 1024 ** 3);
    expect(review.eligibleForAutomatedBackup).toBe(false);
    expect(review.independentDiskVerified).toBe(false);
    expect(review.changesPerformed).toBe(false);
  });
  it('requires a mount selection and cannot infer one from a report', () => {
    expect(reviewObservedTarget(base, '', '100')).toMatchObject({
      status: 'no_selection', eligibleForAutomatedBackup: false, changesPerformed: false
    });
  });
  it('marks insufficient capacity as not recommended', () => {
    const result = reviewObservedTarget(base, '/srv/backups', '500');
    expect(result.status).toBe('not_recommended');
    expect(result.warnings).toContain('below_required_free_space');
  });
  it('fails closed on unavailable mount, missing root identity or missing inventory', () => {
    expect(reviewObservedTarget(base, '/srv/not-observed', '10').warnings).toContain('mount_not_uniquely_observed');
    expect(reviewObservedTarget(null, '/srv/backups', '10').status).toBe('not_recommended');
    const incomplete = {...base, status:'incomplete' as const};
    expect(reviewObservedTarget(incomplete, '/srv/backups', '10').warnings).toContain('root_mount_identity_unavailable');
  });
  it('rejects untrusted or duplicate report paths', () => {
    const duplicate = {...base, mounts:[...base.mounts, ...base.mounts]};
    expect(reviewObservedTarget(duplicate, '/srv/backups', '10').status).toBe('not_recommended');
    const blocked = {...base, mounts:[{...base.mounts[0], eligible_for_automated_backup: true as unknown as false}]};
    expect(reviewObservedTarget(blocked, '/srv/backups', '10').warnings).toContain('mount_not_recommended');
    const unsafe = {...base, mounts:[{...base.mounts[0], mountpoint:'/srv/../etc'}]};
    expect(reviewObservedTarget(unsafe, '/srv/../etc', '10').status).toBe('not_recommended');
    const escaped = {...base, mounts:[{...base.mounts[0], mountpoint:String.raw`/srv/evil\nline`}]};
    expect(reviewObservedTarget(escaped, String.raw`/srv/evil\nline`, '10').warnings)
      .toContain('invalid_selected_mount');
  });
  it('rejects missing, noninteger, negative, zero or over-limit thresholds', () => {
    for(const threshold of ['', '1.1', '-1', '0', '100001', '999999999999', 'NaN', '01e3', ' 10']) {
      const result = reviewObservedTarget(base, '/srv/backups', threshold);
      expect(result.status).toBe('not_recommended');
      expect(result.warnings).toContain('invalid_minimum_free_space');
    }
  });
  it('detects missing or unsafe byte counts without displaying fabricated space', () => {
    for(const capacity of [null, NaN, Infinity, -1, 1.5]) {
      const changed = {...base, mounts:[{...base.mounts[0],available_bytes:capacity}]};
      const result = reviewObservedTarget(changed, '/srv/backups', '10');
      expect(result.status).toBe('not_recommended');
      expect(result.warnings).toContain('capacity_unavailable');
      expect(result.observedAvailableBytes).toBeNull();
    }
  });
  it('honours preflight warnings and never upgrades a rejected mount', () => {
    const changed = {...base, mounts:[{...base.mounts[0],
      status:'not_recommended' as const, reasons:['same_device_as_os_root', 'read_only_mount']}]};
    const result = reviewObservedTarget(changed, '/srv/backups', '10');
    expect(result.warnings).toContain('same_device_as_os_root');
    expect(result.warnings).toContain('read_only_mount');
    expect(result.eligibleForAutomatedBackup).toBe(false);
  });
});
