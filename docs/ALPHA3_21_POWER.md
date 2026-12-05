# Alpha3-21 — always-on server policy

The packaged systemd sleep drop-in blocks suspend, hibernation, hybrid sleep
and suspend-then-hibernate by default. This does not prevent display blanking,
locking, shutdown or reboot. Administrator drop-ins and existing sleep target
masks remain authoritative. Glass shows requested and observed configuration;
it never attempts suspend to prove the policy.

Use Server Setup > Power management, or:

    sudo nexus-power status
    sudo nexus-power always-on --confirm 'ALWAYS-ON NEXUS POWER'
    sudo nexus-power allow-os-sleep --confirm 'ALLOW-OS-SLEEP NEXUS POWER'

The latter shadows only Nexus's vendor drop-in and never removes existing
systemd masks. If an administrator masked sleep targets, local review is
needed to unmask them. Local overrides survive upgrades.

Wake-on-LAN is independent, optional, magic-packet only, and limited to
physical wired Ethernet where ethtool reports support and one active
NetworkManager Ethernet profile can be observed. Nexus modifies only its
saved wake-on-lan property and does not reactivate the interface. The setting
takes effect at a later activation; firmware, standby power and actual wake
remain unverified. No Wake-on-WLAN, packet sender or automatic resume is
provided. Keep always-on enabled for production services.

    sudo nexus-power wol-enable --interface enp1s0 --confirm 'WOL-ENABLE NEXUS POWER'
    sudo nexus-power wol-disable --interface enp1s0 --confirm 'WOL-DISABLE NEXUS POWER'

Replace the interface with the actual supported one. No network mutation,
sleep or wake occurs on package install. Eleven isolated power-policy
regression tests were reported passing during the prior build work; the
integrated DEB, actual systemd configuration, reboot, and hardware wake
acceptance remain outstanding. No production storage or SMB activation.
