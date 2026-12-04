# Nexus

**Your home server. Reimagined.**

Nexus is a Debian-based home-server platform in development, bringing the familiar simplicity of a classic home-server console to a modern, responsive **Classic Glass** interface. The goal is to make backups, recovery, expandable storage and everyday server management understandable without hiding the important details.

![Illustrated Nexus Classic Glass dashboard with translucent blue navigation, server overview, network graphs and storage panels](docs/prototype/network-preview.svg)

*Classic Glass design illustration — displayed metrics and some controls are sample concepts, not evidence of running services.*

## One home for your server

Nexus is designed to bring together:

- **Computers & Backup** — bring Windows, Linux and macOS devices into one view, with meaningful backup status and verified recovery workflows.
- **Recovery Centre** — clear, tested ways to recover a failed machine, with optional network boot and rescue tools.
- **Drive Extender & Guardian** — an expandable storage experience, with independently verified folder-copy policies and transparent disk-health reporting.
- **Server Health & Networking** — real host diagnostics, historical traffic and understandable alerts.
- **Apps & Virtual Machines** — optional management of Docker applications and KVM-based guests through the same console.

Nexus is **local-first**: no required cloud account, no default public management interface, and explicit approval for sensitive operations. It is built on Debian and aims to integrate proven upstream tools rather than replace their backup engines, filesystems or hypervisors.

## Classic Glass

The visual language is inspired by classic blue-glass home-server dashboards: calm navigation, readable status, clear recovery actions and a layout that works on both desktop and mobile. The interactive illustration below is a **prototype**; the connected Glass application is developed separately from the sample-data demo.

[Explore the interactive Classic Glass concept](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html) · [Connected Console source](web/nexus-web/)

## Project status

**Pre-alpha.** The local Core, owner-authenticated HTTPS interface, Glass UI and read-only system/network/disk observations have implementations and automated tests. Backup jobs, verified restores, production storage protection and several planned integrations are **not yet complete**. Nexus should not hold your only copy of important data.

**[Build history and release notes](BUILD/README.md)** · **[Product roadmap](docs/ROADMAP.md)** · **[Architecture](docs/ARCHITECTURE.md)** · **[Source and issues](https://github.com/edworthy/nexus/issues)**

<sub>Inspired by the original home-server console experience; not affiliated with Microsoft. The artwork above is a conceptual preview, not a screenshot of a production-ready system.</sub>
