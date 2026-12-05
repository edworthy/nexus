import type { UrBackupClientsReply, UrBackupFileHistoryReply } from './api';
import type { RestoreComparison } from './restoreComparison';

type Client = UrBackupClientsReply['clients'][number];
export type RecoveryReviewState =
  | 'choose_client' | 'history_missing' | 'history_stale' | 'provider_warning'
  | 'record_missing' | 'comparison_missing' | 'bytes_differ'
  | 'operator_confirmation_missing' | 'manual_review_ready';

export type RecoveryEvidence = {
  schema_version: 1;
  source: 'nexus_local_manual_recovery_review';
  client_id: number | null;
  client_name: string | null;
  history_observed_epoch: number | null;
  provider_file_status: 'reported_ok' | 'reported_not_ok' | 'unknown';
  provider_warning_codes: string[];
  selected_file_record_id: number | null;
  selected_record_kind: 'full_file' | 'incremental_file' | null;
  comparison: 'not_compared' | 'bytes_match' | 'bytes_differ';
  original_sha256: string | null;
  restored_sha256: string | null;
  compared_bytes: number | null;
  operator_confirms_backup_source: boolean;
  operator_confirms_separate_destination: boolean;
  review_state: RecoveryReviewState;
  evidence_collected_locally: true;
  credentials_included: false;
  backup_integrity_verified: false;
  restore_verified: false;
  note: string;
};

/** Local evidence is an operator review aid, never a Nexus restore certification. */
export function buildRecoveryEvidence(
  client: Client | null,
  history: UrBackupFileHistoryReply | null,
  comparison: RestoreComparison | null,
  selectedRecordId: number | null,
  fromBackupConfirmed: boolean,
  separateDestinationConfirmed: boolean,
  nowEpoch: number,
): RecoveryEvidence {
  const ownsHistory = client !== null && history !== null &&
    history.source === 'urbackup_status_and_lastacts' &&
    history.client_id === client.id && history.client_name === client.name &&
    history.backup_integrity_verified === false && history.restore_verified === false;
  const observed = ownsHistory ? history : null;
  const selected = selectedRecordId === null ? null :
    observed?.recent_file_records.find(item => item.record_id === selectedRecordId &&
      item.result === 'provider_recorded' && item.restore_verified === false) ?? null;
  const digest = comparison?.localBytesCompared === true &&
    comparison.sourceSha256 !== null && comparison.restoredSha256 !== null &&
    /^[a-f0-9]{64}$/.test(comparison.sourceSha256) &&
    /^[a-f0-9]{64}$/.test(comparison.restoredSha256);
  const localMatch = digest && comparison?.state === 'matching_bytes' &&
    comparison.sourceSha256 === comparison.restoredSha256 &&
    comparison.bytes > 0 && comparison.backupProvenanceVerified === false;
  const badComparison = comparison?.state === 'different_bytes' ||
    (comparison !== null && !localMatch);
  const observedAt = observed?.observed_epoch ?? null;
  const fresh = observedAt !== null && Number.isSafeInteger(nowEpoch) &&
    Number.isSafeInteger(observedAt) && observedAt >= 946684800 &&
    observedAt <= nowEpoch + 300 && nowEpoch - observedAt <= 1800;
  const warning = observed !== null &&
    (observed.last_file_status !== 'reported_ok' ||
      observed.warning_codes.some(code =>
        ['provider_file_warning', 'provider_issues_nonzero',
          'file_result_unknown', 'no_file_backup_reported', 'last_file_backup_old'].includes(code)));

  let state: RecoveryReviewState = 'choose_client';
  if (client === null) state = 'choose_client';
  else if (observed === null) state = 'history_missing';
  else if (!fresh) state = 'history_stale';
  else if (warning) state = 'provider_warning';
  else if (selected === null) state = 'record_missing';
  else if (badComparison) state = 'bytes_differ';
  else if (!localMatch) state = 'comparison_missing';
  else if (!fromBackupConfirmed || !separateDestinationConfirmed)
    state = 'operator_confirmation_missing';
  else state = 'manual_review_ready';

  return {
    schema_version: 1,
    source: 'nexus_local_manual_recovery_review',
    client_id: client?.id ?? null,
    client_name: client?.name ?? null,
    history_observed_epoch: observedAt,
    provider_file_status: observed?.last_file_status ?? 'unknown',
    provider_warning_codes: observed?.warning_codes.slice() ?? [],
    selected_file_record_id: selected?.record_id ?? null,
    selected_record_kind: selected?.kind ?? null,
    comparison: comparison === null ? 'not_compared' :
      localMatch ? 'bytes_match' : 'bytes_differ',
    original_sha256: digest ? comparison!.sourceSha256 : null,
    restored_sha256: digest ? comparison!.restoredSha256 : null,
    compared_bytes: digest ? comparison!.bytes : null,
    operator_confirms_backup_source: fromBackupConfirmed,
    operator_confirms_separate_destination: separateDestinationConfirmed,
    review_state: state,
    evidence_collected_locally: true,
    credentials_included: false,
    backup_integrity_verified: false,
    restore_verified: false,
    note: 'Operator-supplied provenance and browser byte comparison. Nexus has not independently verified backup origin, integrity, or restoration.',
  };
}
