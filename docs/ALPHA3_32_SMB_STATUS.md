# Alpha3-32 — read-only staged-preview status

The SMB status API now reports whether the protected staging directory is empty, contains safe preview filenames, is unsafe, or cannot be read. When present, the authenticated console displays the share names only. It does not read staged JSON files, target paths, usernames or Samba configuration.

Core remains a systemd dynamic user. The package adds the dedicated `nexus-smb-status` supplementary group and mounts the staging directory read-only for Core. The directory is `root:nexus-smb-status` mode `0750`; staged preview files remain `root:root` mode `0600`. Core can enumerate the directory but cannot open the preview contents. Status validates names, file type, owner, link count, mode and bounded size before showing any names; any unexpected entry suppresses the list.

Package post-install setup creates or migrates only the staging metadata directory after validating existing preview entries. It does not create a preview, modify a backup target, configure Samba, start a service or open a network port. If the directory cannot be validated, Core reports status as unavailable or unsafe.

This status is not proof that a preview's contents are complete, that its target disk is still present, or that Samba is prepared or active. No HTTP write action was added. No DEB or test suite was run for this increment; B011 remains experimental pending installed Debian and real-client acceptance.
