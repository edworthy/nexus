# Alpha3-33 — copy-only staged preview cleanup

The Shared Folders page can now prepare a local cleanup command for each safe
inactive preview name reported by Core. The operator reviews and runs the
command on the server; the browser does not execute it or call a write API.

The command uses the existing `nexus-smb-stage discard` CLI and its exact
confirmation phrase. It removes only that preview JSON file. It does not delete
files from the target, remove an SMB share definition, modify Samba, or stop an
active share. Core still sees names only and cannot read the root-only preview
contents.

The same increment updates the `nexus-web` package dependency floor to Auth
`0.1.0-17`, matching the release version manifest. The operator's local
alpha3-32 build reported the Core and frontend tests passing but exposed one
Web package audit failure caused by stale Auth `0.1.0-16` metadata. The
correction has not yet been rerun through the package test. No DEB or tests were
run for alpha3-33. B011 remains experimental pending installed Debian and real
client acceptance.
