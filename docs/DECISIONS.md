# Project: Nexus — Architecture decision record

Decisions below record the current project direction as of 2026-12-02. Status is either **Accepted (planning)** or **Proposed**; implementation may change following benchmarks and testing.

## ADR-001 — Debian 13 is the base (Accepted, planning)

**Decision:** Target Debian 13 Trixie. GNOME is supported, not required; support headless servers.  
**Reason:** stable apt ecosystem, long-running server suitability, common upstream packaging.  
**Consequences:** maintain compatibility with Debian package/library versions; test upgrade paths.

## ADR-002 — Modular Debian packages (Accepted, planning)

**Decision:** Distribute a lightweight meta package and core/web package, with feature packages that install only on opt-in.  
**Reason:** avoid maintaining a custom installer ISO or requiring all services on every host.  
**Consequences:** package relationships and maintainer scripts need thorough testing.

## ADR-003 — Glass Console (Accepted, planning)

**Decision:** Preserve the distinct blue, WHS-inspired classic glass identity, with accessible light/dark themes, mobile layouts and honest health states.  
**Reason:** recognisable and friendly user experience.  
**Consequences:** no fake health data in production; contrast and keyboard support required.

## ADR-004 — Reuse existing service engines (Accepted, planning)

**Decision:** integrate UrBackup, ReaR, Samba, Docker, ZFS and libvirt rather than build proprietary replacements.  
**Reason:** smaller risk, proven ecosystem and easier future maintenance.  
**Consequences:** adapter versioning, licensing audit, support matrices and integration testing essential.

## ADR-005 — Backend technology (Proposed)

**Decision:** prototype ASP.NET Core API with SQLite state and a minimal, restricted privileged helper.  
**Reason:** typed APIs, good Linux service support and Windows/Linux engineering familiarity.  
**Revisit when:** proof of concept and packaging costs are measurable.

## ADR-006 — Storage strategy (Proposed)

**Decision:** start with read-only device inventory and Samba; evaluate ZFS for protected pools, mergerfs/SnapRAID for mixed-drive storage.  
**Reason:** disk writes carry high data-loss risk; Drive Extender semantics must not be overstated.  
**Constraint:** SnapRAID's periodic parity is not realtime redundant storage for active databases, VMs or backups.

## ADR-007 — Network/security defaults (Accepted, planning)

**Decision:** local access by default, no UPnP, short-lived setup process, HTTPS/auth, privileged operations behind an allowlist.  
**Reason:** home servers contain sensitive personal data and backups.

## ADR-008 — Recovery support claims (Accepted, planning)

**Decision:** advertise a platform's bare-metal recovery only after successful isolated blank-disk restore and boot tests.  
**Reason:** a backup that cannot restore is not protection.

## ADR-009 — Licensing (Open)

**Decision pending:** select Nexus source license and review all integrated engine redistribution / network-service obligations before publishing binaries.  
**Note:** acknowledging upstream projects does not itself satisfy licensing obligations.

## ADR-010 — Project identity (Accepted, planning)

**Decision:** use **Project: Nexus** publicly as working product identity and **Genesis** as 0.1 milestone codename.  
**Note:** perform trademark/branding review before a commercial launch.
