# Nexus Recovery v0.1.0-alpha.1 — first runnable build

This is the **first source build** of the optional Project: Nexus recovery module, developed against Debian 13 and tested locally in isolated HTTP tests. It is **not** a complete home server or a working bare-metal recovery tool yet.

## What works

- Local-only read-only Glass-inspired web dashboard on `http://127.0.0.1:8765/`.
- Real, read-only uptime, memory and per-interface RX/TX byte counters from Linux (`/proc`, `/sys`). Chart history exists **only in the browser session**.
- Separate iPXE boot-menu endpoint `http://127.0.0.1:8766/boot.ipxe`, without any enabled rescue images.
- Optional manually approved, SHA-256-verified local `.ipxe` image scripts; invalid, modified, unpublished and traversing scripts do not appear.
- `systemd` service with dynamic unprivileged account, read-only system restrictions and loopback-only default listeners.
- Debian `.deb` installer with conservative config, opt-in network exposure and no DHCP, TFTP, disk, firewall or partition modification.

## Not yet implemented

- No full Nexus core API, authentication, production backup dashboard or integrated GNOME launcher.
- No self-hosted netboot.xyz bootloader/TFTP daemon or router DHCP configuration. You provide an existing iPXE/netboot.xyz bootstrap to chain the Nexus HTTP endpoint.
- No ReaR rescue image generation, UrBackup Restore Stick PXE adaptation, macOS PXE, bare-metal restore, or Secure Boot validation.
- No persistent 24-hour/7-day network history or gateway flow inspection.

## Install Debian 13

```sh
sudo apt install ./nexus-recovery_0.1.0-3_all.deb
systemctl status nexus-recovery --no-pager
```

Open **http://127.0.0.1:8765/** on the Debian machine. For remote administration, prefer an SSH tunnel instead of binding the unprotected admin page to the network:

```sh
ssh -L 8765:127.0.0.1:8765 your-user@debian-host
```

Then open `http://127.0.0.1:8765/` on your own computer.

The first install starts the local service if systemd is running. **Nothing is advertised via LAN or DHCP by default.** `nexus-recovery` is independent from the existing standalone Classic Glass prototype.

## Building from source

On Debian 13 (or a Debian-compatible build environment):

```sh
python3 -m unittest discover -s tests -v
./packaging/build-deb.sh
sudo apt install ./dist/nexus-recovery_0.1.0-3_all.deb
```

The package requires Python 3.11+ and systemd. It contains no third-party Python packages.

## Preparing a LAN iPXE chain (advanced test only)

1. Keep an existing DHCP server in control; do not install a second DHCP server.
2. Edit `/etc/nexus-recovery/config.json` as administrator, setting `boot_host` to your Debian host's actual **LAN IPv4 address**, and `advertise_host` to the **same reachable address**. Leave `admin_host: 127.0.0.1` unchanged.
3. Restart the service: `sudo systemctl restart nexus-recovery`.
4. On an **already running iPXE** boot environment, select a shell and chain:

```ipxe
chain http://YOUR_NEXUS_IPV4:8766/boot.ipxe
```

A bootable UEFI/BIOS iPXE binary, HTTPS support and the router's boot filename rules are separate concerns; see the [netboot.xyz quick start](https://netboot.xyz/docs/quick-start/). The script's local menu is intentionally **non-destructive** until an administrator publishes a verified image.

The service does not expose the admin page on the LAN: the boot listener offers only `/boot.ipxe`, `/healthz`, and verified `/images/<name>.ipxe` assets. No secret credentials or decryption keys should be placed in scripts or URLs.

## Publishing a tested ReaR chain script (future lab use)

1. Produce and boot-test a client-specific ReaR rescue image and create an iPXE chain script that loads the correctly hosted kernel/initrd.
2. Copy the tested chain script into `/var/lib/nexus-recovery/images/` (use a stable name ending in `.ipxe`).
3. Compute `sha256sum` of the file and create a matching entry in **`/etc/nexus-recovery/images.json`**:

```json
[
  {
    "id": "debian_lab",
    "label": "Debian 13 laboratory rescue",
    "file": "debian_lab.ipxe",
    "sha256": "REPLACE_WITH_64_CHARACTER_LOWERCASE_SHA256",
    "approved": true
  }
]
```

4. Do not use this workflow on a real computer until the rescue boot **and** complete blank-disk restore have been independently verified. Protect the root-owned manifest; the service filters out invalid or checksum-mismatched entries. Keep scripts free of permanent secrets.

## Uninstall and logging

```sh
journalctl -u nexus-recovery -n 100 --no-pager
sudo apt remove nexus-recovery
```

The service is disabled/removed; administrator-created recovery images are intentionally not deleted by the package scripts. Configuration is handled as a Debian conffile and preserved/removed according to package-manager options.

## Project tracking

- [Recovery implementation](https://github.com/edworthy/nexus/issues/7)
- [PXE service](https://github.com/edworthy/nexus/issues/12)
- [Architecture and safeguards](https://github.com/edworthy/nexus/blob/main/docs/NETWORK_RECOVERY.md)
