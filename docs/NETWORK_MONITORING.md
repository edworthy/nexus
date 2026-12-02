# Project: Nexus — Network telemetry and traffic insights

**Planning specification — 2026-12-02.** The Classic Glass prototype currently uses **deterministic simulated traffic**; its apparent live rates and 24-hour/7-day charts are not real measurements.

## Current implementation state (B009, CI passed)

**Stage A host traffic is now implemented**: live Linux RX/TX Mbps for individual interfaces, a single physical/wireless NIC total that excludes bridge/VLAN double counting, private locally persisted 5-minute buckets (24 hours) and hourly buckets (seven days), plus authenticated Glass charts. Data are actual kernel counters; missing samples are not zero. [B009 source and acceptance](B009_QA.md) · [CI](https://github.com/edworthy/nexus/actions/runs/46967734156).

**Important:** Stage B **is not implemented**: client/source-destination breakdown, web/Internet traffic, DNS names, VLAN-to-client identification and any router flow source are all **B036** future work. This document's full list below is a **target state**, not a claim that those features exist in B009.

## What the console shows

- **Live network traffic:** inbound and outbound Mbps with an auto-refreshing summary card.
- **Historical traffic:** 24-hour and 7-day time-series lines, with selectable ranges, average and peak throughput.
- **Categories:** client/LAN traffic vs Internet/WAN (web) traffic, using non-overlapping accounting for measured bytes.
- **Web traffic breakdown:** source clients and destination remote service/domain/IP groups, aggregated by transfer volume and share.
- **Detail views:** time range, classification and traffic value, with a data-source explanation.
- **Health tab:** an expanded view of the same measurements.

## Measurement scope: do not overclaim

**Stage A — Debian host telemetry (early releases):**

- Read Linux interface RX/TX byte counters from `/sys/class/net/*/statistics/` or `/proc/net/dev`, calculate bytes/sec and Mbps from monotonic deltas.
- Detect counter rollover, service restart, unavailable interfaces, VPN bridges and virtual interfaces.
- Display per-interface utilization, totals and 24h/7d locally retained time buckets (R/X boundaries must be documented).
- Host interfaces alone **cannot attribute all LAN clients' remote destinations**. Do not label host observations as a complete router-wide accounting system.
- Avoid double counting virtual bridge/veth and physical interface counters.

**Stage B — optional whole-network sources (later workstream):**

- Integrate opt-in router/gateway API or flow exporters (NetFlow v9, IPFIX, sFlow) to attribute client IP ↔ destination IP, protocols, ports, direction and bytes. Where supported, map client IP to a friendly name from DHCP inventory.
- For example Firewalla/pfSense/OPNsense integrations can be evaluated, but never claim a universal router interface.
- DNS log integration can **optionally** enrich destination IPs to names; DNS caching, CDNs, DoH and VPNs make attribution partial.
- **TLS/HTTPS:** flow export does not expose full URLs, HTTP content or reliably identify all websites. Show "unclassified" rather than guessing.
- LAN-vs-WAN separation depends on configured interface roles and gateway topology; exclude bridge duplicates and router self-traffic from client totals where applicable.

## Suggested persisted data model

- `interfaces`: stable ID, name, role, device type, link state/speed, collection source.
- `rate_samples`: UTC timestamp, interface ID, rx_bytes_delta, tx_bytes_delta, interval_seconds, collection quality.
- `flow_buckets`: UTC bucket, source IP/client ID, destination IP/domain classification if known, direction, bytes, protocol, collector ID.
- `retention`: rolling high-resolution samples (e.g. 60 seconds) and aggregated 5m/1h/daily buckets based on user policy.
- Last update timestamp, confidence/data coverage and stale/error states on all cards.

No raw packet payload capture is required for the proposed features.

## UI / safety

- Clear status: **Sample**, **Host only**, **Gateway connected**, **Partial attribution**, **Stale**, **Offline**.
- Privacy-first: opt-in collection, configurable retention, restricted user access, no default third-party analytics upload, and an option to purge history.
- Host/API uses least privilege; never give the browser direct packet-capture permissions.
- Historical range should preserve bandwidth units, exact time zones and rate vs transferred-volume semantics.
- For remote access use authenticated HTTPS/VPN, never public open traffic logs by default.

## Engineering milestones

**Genesis 0.1:** host interface counters + real rate deltas + read-only interface details + sample UI replacement. Network graphs may initially use local host telemetry only.

**Network insights extension (after secure core):** historical storage/time aggregation, chart selector, alerts, per-interface drilldown, opt-in gateway flows, and source/destination breakdown.

## Acceptance tests

- [ ] Accurate RX/TX Mbps vs known test traffic (iperf3) on Debian 13.
- [ ] Correct cumulative bytes and mean/peak across midnight, daylight saving transitions and restart.
- [ ] No double counting bridge/veth and physical NIC traffic.
- [ ] Host-only mode never invents source/destination telemetry.
- [ ] Gateway flow ingestion validated against a small recorded test fixture.
- [ ] Privacy settings, retention and access control tested.
- [ ] Responsive charts, 24-hour/7-day selection, empty/offline states and keyboard navigation tested.
- [ ] Clearly distinguish captured IPs from enriched/unknown domains and do not infer full HTTPS URLs.

## Prototype

[Open Nexus network dashboard](https://raw.githack.com/edworthy/nexus/main/docs/prototype/index.html#overview)

All rates, graph points and destinations in the HTML prototype are **illustrative**, not live network data.
