/** Fixed, user-reviewable Linux UrBackup client setup commands. No remote shell. */
export type LinuxFolderPreset = 'test' | 'documents' | 'pictures';

export type LinuxSetupObservation = {
  serverInstalled: boolean;
  serviceActive: boolean;
  clientListRead: boolean;
  clientSelected: boolean;
  clientOnline: boolean;
  fileBackupEpoch: number | null;
};

export type LinuxSetupReadiness =
  'server_unavailable' | 'read_status' | 'select_client'
  | 'client_offline' | 'connected_unverified' | 'backup_reported';

export function linuxSetupReadiness(input: LinuxSetupObservation): LinuxSetupReadiness {
  if (!input.serverInstalled || !input.serviceActive) return 'server_unavailable';
  if (!input.clientListRead) return 'read_status';
  if (!input.clientSelected) return 'select_client';
  if (!input.clientOnline) return 'client_offline';
  if (input.fileBackupEpoch === null || !Number.isSafeInteger(input.fileBackupEpoch) ||
      input.fileBackupEpoch <= 0) return 'connected_unverified';
  return 'backup_reported';
}

/**
 * All choices use fixed paths expanded on the Linux client by its *own* shell.
 * Never interpolate user-supplied paths or accept an arbitrary shell fragment.
 * The client may require sudo for modifying the backup set (pw_change.txt).
 */
export function linuxSetupCommand(preset: LinuxFolderPreset): string {
  switch (preset) {
    case 'test':
      return 'mkdir -p "$HOME/NexusBackupTest" && sudo urbackupclientctl add-backupdir --path "$HOME/NexusBackupTest" --no-follow-symlinks --one-filesystem && urbackupclientctl list-backupdirs';
    case 'documents':
      return 'test -d "$HOME/Documents" && sudo urbackupclientctl add-backupdir --path "$HOME/Documents" --no-follow-symlinks --one-filesystem && urbackupclientctl list-backupdirs';
    case 'pictures':
      return 'test -d "$HOME/Pictures" && sudo urbackupclientctl add-backupdir --path "$HOME/Pictures" --no-follow-symlinks --one-filesystem && urbackupclientctl list-backupdirs';
    default: {
      const exhaustive: never = preset;
      throw new Error('Unrecognised Linux backup folder preset: '+String(exhaustive));
    }
  }
}
