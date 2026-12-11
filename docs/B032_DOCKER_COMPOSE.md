# B032 — Docker and Compose module

Alpha3-67 adds the first bounded Docker management path to the Applications page.
The milestone is **implemented but unverified** until the lifecycle is exercised
on Debian 13 and in a disposable VM.

## What is included

- Owner-only status for the Docker Engine, Compose v2 and one Nexus sample.
- Optional install of Debian 13 `docker.io` and `docker-compose` packages. The
  install action simulates an APT transaction with package removals disabled,
  then enables and starts Docker. It does not run during Suite installation.
- Fixed Compose actions to create/start, update, restart, stop and remove one
  Nginx sample service.
- Observed container state, health, CPU and memory, plus the persistent sample
  directory's measured size.
- A root-owned host directory at `/var/lib/nexus-containers/sample/data` for
  the sample site. Removing the container does not remove this directory.

## Boundaries

- The console sends fixed action IDs through the existing owner-authenticated,
  password-reauthenticated setup broker. No user-supplied image, command, path,
  port or Compose document is accepted.
- The web process has no Docker socket access. Nexus does not add users to the
  Docker group. The Engine itself remains a rootful Docker daemon, so its
  installation requires explicit owner action and can change host firewall
  rules.
- The sample has a read-only container filesystem, dropped capabilities,
  `no-new-privileges`, CPU/memory/PID limits and a read-only bind mount for
  content. Its host port is fixed to `127.0.0.1:8180`; LAN/VPN reachability is
  neither enabled nor asserted.
- Image updates are manual owner actions. The sample is not part of the
  reviewed application catalogue; Jellyfin, Home Assistant, Immich and
  Nextcloud remain B033.
- The remove action removes only the fixed sample container. It keeps the
  Compose network, host data and fixed manifest; no volume-deletion option is
  used.

## Acceptance still required

On a disposable Debian 13 VM, verify package installation and service startup,
create and browse the sample locally, inspect CPU/memory and port binding,
update/restart/stop/start/remove it, and confirm the data directory remains
unchanged after container removal and re-creation. Also verify no Docker socket
is mounted into Nexus and no account is added to the Docker group. No live Engine
or VM acceptance has been performed by this build.
