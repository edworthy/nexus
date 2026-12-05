# Alpha3-31 — offline SMB staging command

The Shared Folders page now offers the next operator-controlled step after the read-only plan: display and copy a `sudo nexus-smb-stage stage` command for an inactive preview. The command uses the currently selected observed mount and the validated share name, user and minimum free-space threshold. User-controlled values are shell-quoted.

The command appears only after the browser has generated the planner command. The operator must run and review the planner output on the server before choosing to run the staging command. The stage CLI repeats current host checks, requires its exact confirmation phrase and creates only a root-owned JSON preview under `/var/lib/nexus-smb-stage`. That file is not included by Samba. The browser does not execute commands, call a write endpoint or change the host.

The connected-console test's stale assertion for the former Shared Folders placeholder was updated to reflect the alpha3-30 page. The operator reported one failing frontend test among 47; the suite was not rerun for this source increment.

This source-only milestone does not configure or start Samba, create a user, grant an ACL, verify physical disk independence, change firewall rules or prove Windows/Linux access. No DEB was built. B011 remains experimental and incomplete.
