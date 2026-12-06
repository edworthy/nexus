# Alpha3-51 — GTK4 Linux Client GUI

**Scope:** standalone Linux endpoint package with folder picker and local
approval; source and Debian artifact built, headless checks passing.
**Not yet accepted:** GTK launch, actual UrBackup folder registration and
desktop PolicyKit interaction on Debian 13 and Ubuntu 26.04.

## Included now

- GTK4 desktop launcher, single-folder picker, approval checkbox and a
  separate administrator authentication prompt for each folder addition.
- Read-only detection of the locally installed UrBackup CLI, client status,
  reported server count and current backup-directory list.
- Local, bounded PolicyKit helper; no remotely supplied shell commands or
  privileged server-side agent. Folder additions use only an allowlisted
  local UrBackup command and a non-hidden home subdirectory.
- Duplicate detection, bounded CLI timeouts, strict readback and honest
  unknown/cancelled/failure states. No automatic retries.
- Optional standalone nexus-linux-client_0.1.0-1_all.deb. The existing
  headless nexus-suite remains independent of GTK4 and pkexec.

## Outside Alpha3-51

No automatic UrBackup installation, server pairing, source access outside
home, effective server folder/schedule verification, completed backup,
retention enforcement, disk image or recovery verification. Linux system
imaging remains a separate rescue project. Never call a machine protected
just because this local folder list contains a selected directory.

## Acceptance before merging into Alpha3-50 / main

1. Run bash ./build-next-deb.sh --preflight, --fast and --full.
2. Verify reproducible standalone client DEB, dependency resolution and
   PolicyKit policy scope on disposable Debian 13 and Ubuntu 26.04.
3. Install on a real GNOME desktop with an official UrBackup client,
   launch via application menu and select Documents (including spaces).
4. Check permission denial, cancellation, missing binary or backend,
   servers: [], symlinked/system paths, malformed readback, and no retry
   when write outcome is unknown.
5. Read back the exact UrBackup folder locally, then independently test
   server discovery, actual scheduled backup and hash-matched restore
   before reporting real protection.

## Planned follow-on slices

- Alpha3-52: local consent-based server pairing, discovery and connection.
- Alpha3-53: effective folder and automatic policy/retention verification.
- Alpha3-54: real backup and independently verified file restore.
- Alpha3-55: simple consolidated protection dashboard.

Reference: https://www.urbackup.org/administration_manual.html
PolicyKit: https://manpages.debian.org/trixie/pkexec/pkexec.1.en.html
