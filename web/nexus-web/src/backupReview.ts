/** B011 client-only review of observed mounts. NEVER a capability/approval grant.
 *
 * This is advisory UX for the already authenticated read-only mount inventory.
 * The authoritative CLI has its own path/permission validation. The web console
 * cannot configure Samba, write to a drive or approve a backup repository.
 */
import type { BackupTargets } from './api';

export type TargetReview = {
  status: 'no_selection' | 'not_recommended' | 'review_required';
  warnings: string[];
  minimumFreeGiB: number | null;
  observedAvailableBytes: number | null;
  eligibleForAutomatedBackup: false;
  independentDiskVerified: false;
  changesPerformed: false;
};

const NO_APPROVAL = {
  eligibleForAutomatedBackup: false as const,
  independentDiskVerified: false as const,
  changesPerformed: false as const
};

/** Bytes should only be shown when supplied as a finite, nonnegative integer. */
function safeBytes(value: unknown): number | null {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : null;
}

export function reviewObservedTarget(
  report: BackupTargets | null,
  mountpoint: string,
  minimumFreeGiBRaw: string
): TargetReview {
  const minimumFreeGiB = /^\d{1,6}$/.test(minimumFreeGiBRaw)
    ? Number(minimumFreeGiBRaw) : null;
  const validThreshold = minimumFreeGiB !== null && minimumFreeGiB >= 1 && minimumFreeGiB <= 100000;
  if (!mountpoint) {
    return { status: 'no_selection', warnings: [], minimumFreeGiB: validThreshold ? minimumFreeGiB : null,
      observedAvailableBytes: null, ...NO_APPROVAL };
  }
  const warnings: string[] = [];
  const canonicalPath = (mountpoint.startsWith('/srv/') || mountpoint.startsWith('/mnt/') ||
    mountpoint.startsWith('/media/')) &&
    mountpoint.trim() === mountpoint &&
    !mountpoint.includes('\\') &&
    !/[\x00-\x1f\x7f]/.test(mountpoint) &&
    mountpoint.split('/').slice(1).every(segment => segment.length > 0 && segment !== '.' && segment !== '..');
  if (!canonicalPath) warnings.push('invalid_selected_mount');
  if (!validThreshold) warnings.push('invalid_minimum_free_space');
  const trustedReport = report?.api_version === 'v1' &&
    report.source === 'linux_mountinfo_statvfs_read_only' &&
    report.scope === 'nexus_host_local_mounts' && report.data_simulated === false &&
    report.privileged_actions === false && report.repository_status === 'not_configured' &&
    report.smb_status === 'not_configured' && report.status === 'available' &&
    Array.isArray(report.mounts) && report.mounts.length <= 128;
  if (!trustedReport) warnings.push('root_mount_identity_unavailable');

  // Never use a free-text path: only match one path in the live, authenticated report.
  const matches = (trustedReport ? report.mounts : []).filter(mount => mount.mountpoint === mountpoint);
  const selected = matches.length === 1 ? matches[0] : null;
  if (!selected) warnings.push('mount_not_uniquely_observed');
  const available = safeBytes(selected?.available_bytes);
  if (selected) {
    if (selected.status !== 'candidate_unverified' || selected.eligible_for_automated_backup !== false ||
        selected.operator_must_verify_independent_disk !== true) {
      warnings.push('mount_not_recommended');
    }
    if (Array.isArray(selected.reasons)) {
      warnings.push(...selected.reasons.filter(reason => typeof reason === 'string'));
    } else {
      warnings.push('mount_reasons_unavailable');
    }
    if (available === null) warnings.push('capacity_unavailable');
    else if (validThreshold && available < minimumFreeGiB! * 1024 ** 3) {
      warnings.push('below_required_free_space');
    }
  }
  const uniqueWarnings = [...new Set(warnings)];
  return {
    status: uniqueWarnings.length ? 'not_recommended' : 'review_required',
    warnings: uniqueWarnings,
    minimumFreeGiB: validThreshold ? minimumFreeGiB : null,
    observedAvailableBytes: available,
    ...NO_APPROVAL
  };
}
