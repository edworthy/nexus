# Alpha3-30 — Shared Folders planning

The Glass Shared Folders page now consumes the existing authenticated, read-only backup-target and SMB-service observations. It lets the operator select only a currently observed mountpoint, set a minimum free-space threshold, and enter a proposed share and dedicated username. The client preview refuses malformed or non-recommended inputs and displays a shell-quoted `nexus-smb-plan` command.

The command remains an operator action on the server. The browser does not execute it, access Samba configuration, create users, grant ACLs, stage shares, or activate the service. The CLI performs its own fresh checks. A capacity pass is not proof of a separate physical disk or backup approval. The page shows `enabled`, `shares`, client access and firewall status as separate observations and does not infer successful access from an active service.

This is a source-only alpha3-30 milestone. No DEB or package/archive test was built or run. Real Debian Samba service, Windows/Linux access, guest denial, permission inheritance, reboot, disk removal and rollback checks remain outstanding. B011 remains experimental and incomplete.
