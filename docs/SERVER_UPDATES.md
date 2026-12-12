# Nexus Suite ZIP updates

Nexus Server can accept a locally supplied Nexus Suite release from
**Components & maintenance**. The upload is staged and simulated first. It is
not installed until the owner reviews the APT transaction and confirms a
second time.

## Build a release ZIP

The normal server package build creates both the installable DEB and its upload
archive:

    bash packages/nexus-suite/build-deb.sh

The output directory contains the Nexus Suite DEB, its SHA-256 file,
nexus-suite-update_<version>.zip, and the ZIP checksum. To create an archive
from an already-built DEB:

    python3 packages/nexus-suite/packaging/build_update_archive.py \
      out/nexus-suite/nexus-suite_<version>_all.deb out/nexus-suite

The ZIP has exactly two entries: manifest.json and nexus-suite.deb. The
manifest binds the Nexus Suite package name, version, all architecture and
DEB SHA-256. The server accepts ZIPs up to 151 MiB and DEBs up to 150 MiB.

## Upload and apply

1. Open **Components & maintenance** and select the release ZIP.
2. Re-enter the current owner password and choose **Upload and review ZIP**.
3. Wait for validation and APT simulation. Confirm the package version, hash,
   and every transaction row. Unexpected dependency changes, removals or
   package identities block the plan.
4. During a maintenance window, re-enter the owner password, acknowledge
   backups and downtime, type the displayed version-specific phrase, and apply
   the reviewed plan.

The review expires after five minutes. Before applying, Nexus checks the
installed and target versions, archive hash, APT simulation and workload
blockers again. A root-run APT pre-install hook validates the exact package
transaction. Nexus does not reboot automatically. The package manager may
restart Nexus services while the update runs.

The first successful ZIP-managed update is retained as the current archive.
After another ZIP-managed update, the previous managed release is available
for a separate rollback review and apply. Nexus does not claim rollback before
it has an archived release to restore. Each rollback is also simulated,
requires a fresh password and version-specific phrase, and is checked by the
APT pre-install hook.

## Trust and recovery

The checksum detects corruption or changes between upload, review and apply.
It is not a publisher signature. A local DEB can run maintainer scripts as
root, so only upload files obtained from a trusted Nexus release source. The
owner password and typed confirmation authorize the package; the server does
not independently authenticate its publisher.

If the connection fails after upload or apply, check the persistent maintenance
status before retrying. Nexus does not automatically replay interrupted package
transactions. If status reports a failed or interrupted update, inspect
dpkg audit, the package database and the local system journal before using
APT again. A failed APT transaction may need local administrator recovery. Do
not assume that a retained rollback archive proves data backups or restore
access.
