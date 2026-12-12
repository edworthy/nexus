/** B007: typed same-origin-only API. Never holds or logs the HttpOnly cookie. */
export type Role = 'owner' | 'viewer';
export type AuthStatus = { setup_required: boolean; https: boolean; remote_access: boolean };
export type Me = { username: string; role: Role; csrf: string; expires: number };
export type Capability = { id: string; name: string; state: string; description: string;
  actions_enabled: boolean; data_verified: boolean };
export type CapabilitiesReply = { api_version: string; data: Capability[] };
export type UserRecord = { username: string; role: Role };
export type ActivityRecord = { timestamp: number; action: string; actor: string; subject: string };
export type LinuxClientPackageInfo = {api_version:'v1';source:'nexus_suite_bundled_linux_client';
  package:'nexus-linux-client';version:string;sha256:string;download_url:string;checksum_url:string;
  nexus_url:string|null;tls_fingerprint:string|null;data_simulated:false};
export type HostReading = { status: 'available' | 'unavailable' | 'warming_up'; usage_percent?: number | null; seconds?: number | null;
  total_bytes?: number | null; available_bytes?: number | null; used_bytes?: number | null;
  swap_total_bytes?: number | null; swap_used_bytes?: number | null; path?: string; logical_cores?: number | null };
export type GraphicsReading = {device:string;name:string;vendor_id:string|null;device_id:string|null;driver:string|null;
  usage_percent:number|null;status:'available'|'unavailable';load_source:string|null;reported_vram_total_bytes:number|null;reported_vram_used_bytes:number|null;
  sensors?:{gfx_clock_mhz:number|null;memory_clock_mhz:number|null;gpu_temperature_celsius:number|null;
    reported_soc_power_w:number|null;fan_rpm:number|null;memory_busy_percent:number|null}|null};
export type CpuThread = {cpu:number;usage_percent:number|null;status:'available'|'warming_up';
  scaling_khz:number|null;governor:string|null;driver:string|null};
export type CpuThreadReadings = {status:'available'|'unavailable';threads:CpuThread[];truncated:boolean;frequency_source:'scaling_cur_freq'};
export type InstalledBuild = {status:'installed'|'unavailable';source:'dpkg_database';package:'nexus-suite'|'nexus-web'|null;version:string|null};
export type HostTelemetry = { api_version: 'v1'; source: 'linux_kernel_read_only'; scope: 'nexus_host_only';
  sampled_at: string; data_simulated: false; system: { os: string; debian_version?: string | null; kernel: string; architecture: string }; cpu: HostReading; memory: HostReading; uptime: HostReading;
  root_filesystem: HostReading; temperatures: { status: 'available' | 'unavailable'; readings: { label: string; celsius: number; source: string }[] };
  hardware?:{cpu_model:string|null;cpu_vendor?:'AMD'|'Intel'|null;manufacturer:string|null;product:string|null}|null; graphics?:GraphicsReading[]|null;
  cpu_threads?:CpuThreadReadings|null;
  services: Record<string, string>; unavailable: string[]; privileged_actions: false };
export type TrafficInterface = {name:string;kind:'physical'|'wireless'|'bridge'|'vlan'|'bond'|'virtual';physical_total:boolean;
  status:'available'|'warming_up'|'unavailable'|'stale';rx_mbps:number|null;tx_mbps:number|null};
export type NetworkLive = {api_version:'v1';source:'linux_proc_net_dev';scope:'nexus_host_interfaces_only';data_simulated:false;
  sampled_at:string;status:'available'|'warming_up'|'unavailable'|'stale';
  physical_totals:{status:string;rx_mbps:number|null;tx_mbps:number|null};
  interfaces:TrafficInterface[];history_recording:string;web_destinations:'not_collected';
  client_attribution:'not_available_without_gateway'};
export type NetworkBucket = {start_epoch:number;rx_bytes:number;tx_bytes:number;observed_seconds:number};
export type NetworkHistory = {api_version:'v1';source:'linux_proc_net_dev';scope:'nexus_host_interfaces_only';data_simulated:false;
  status:'available'|'collecting'|'unavailable';period:'24h'|'7d';sampled_at:string;resolution_seconds:number;
  aggregate:'physical_nics_only';points:NetworkBucket[]};

export type DiskInventory = { api_version:'v1'; source:'linux_sysfs_read_only'; scope:'nexus_host_block_devices_only';
  data_simulated:false; status:'available'|'unavailable'; sampled_at:string; device_count:number;
  inventory_truncated?:boolean;
  io_activity_status?:'omitted_large_inventory';
  smart_monitoring:'enabled'|'stale'|'unavailable'; filesystem_detection:string; mount_scope:string;
  unassigned_detection:string; privileged_operations:false;
  disks:Array<{name:string;sysfs_dev:string|null;stable_id:string|null;
    identity_status:'unique_reported'|'duplicate_reported_id'|'inventory_incomplete'|'unavailable';
    identity_conflicts?:Array<'wwid'|'serial'>;
    wwid:string|null;serial:string|null;model:string|null;vendor:string|null;
    capacity_bytes:number|null;media:string;read_only:boolean|null;removable:boolean|null;
    filesystem:string;filesystem_uuid:string|null;mount_status:string;mountpoints:string[];
    partitions:Array<{name:string;number:number|null;size_bytes:number|null;
      filesystem:string;filesystem_uuid:string|null;partition_uuid:string|null;
      mount_status:string;mountpoints:string[];filesystem_source:string}>;
    smart:{status:'available'|'standby'|'unavailable';health:'passed'|'failed'|'unknown';temperature_c:number|null;reason:string};
    io_activity?:{status:'available'|'warming_up'|'unavailable';reason:string;read_bytes_per_second:number|null;
      write_bytes_per_second:number|null;interval_seconds:number|null}|null;
    assignment:string;eligible_for_pool:false}> };
export type SmbServiceStatus = {
  api_version: 'v1'; source: 'systemd_read_only';
  status: 'active'|'inactive'|'unavailable'; enabled: boolean|null;
  privileged_actions: false; configured_shares: 'unverified';
  firewall_verified: false; windows_linux_access_verified: false;
  backup_restore_verified: false;
  staged_previews:{status:'empty'|'present'|'unavailable'|'unsafe';count:number|null;
    shares:string[];preview_contents_read:false;active:false;privileged_actions:false;note:string};
  note: string;
};
export type UrBackupManagementInspection={
  api_version:'v1';source:'urbackup_selected_client_settings';
  scope:'one_selected_client_file_policy';data_simulated:false;
  client_id:number;client_name:string;client_os:'windows'|'linux';
  observed_epoch:number;revision:string;
  schedule_seconds:{incremental:number;full:number};
  retention_max_counts:{incremental:number;full:number};
  retention_min_counts:{incremental:number;full:number};
  excluded_patterns:string;client_os_verified:false;
  effective_client_folders_verified:false;
  backup_repository_verified:false;automatic_backups_active:false;
  backup_completed:false;restore_verified:false;credentials_stored:false;note:string;
};
export type UrBackupManagementSaved={
  api_version:'v1';source:'urbackup_selected_client_settings_readback';
  scope:'one_selected_client_file_policy';data_simulated:false;
  client_id:number;client_name:string;client_os:'windows'|'linux';
  schedule:'standard'|'daily'|'frequent';
  retention:'keep'|'compact'|'balanced'|'extended';
  exclusions:'keep'|'none'|'temporary'|'developer';
  policy_saved:true;policy_readback_verified:true;
  retention_changed:boolean;exclusions_changed:boolean;
  client_os_verified:false;effective_client_folders_verified:false;
  backup_repository_verified:false;automatic_backups_active:false;
  backup_completed:false;restore_verified:false;credentials_stored:false;note:string;
};
export type UrBackupScheduleReply = {
  api_version:'v1';source:'urbackup_client_settings_readback';
  scope:'one_selected_client_schedule';data_simulated:false;
  client_id:number;client_name:string;client_os:'windows'|'linux';
  backup_mode:'files'|'windows_image'|'both';schedule:'standard'|'daily'|'frequent';
  policy_saved:true;policy_readback_verified:true;client_os_verified:false;
  client_backup_folders_verified:false;global_image_enabled_verified:false;
  automatic_backups_active:false;backup_repository_verified:false;
  backup_completed:false;restore_verified:false;credentials_stored:false;note:string;
};
export type UrBackupStatus = {
  api_version: 'v1'; source: 'local_dpkg_systemd_read_only'; scope: 'nexus_host_only';
  data_simulated: false; package: 'urbackup-server';
  package_status: 'installed'|'not_installed'|'unavailable';
  service_unit: 'urbackupsrv.service'|'urbackup-server.service'|null;
  service_status: 'active'|'inactive'|'failed'|'activating'|'deactivating'|'not_found'|'unavailable'|'ambiguous';
  service_active: boolean|null; service_enabled: boolean|null;
  local_web_port: {host:'127.0.0.1';port:55414;status:'not_checked'|'not_reachable'|'reachable_unverified';transport:'tcp_connect_only';service_identity_verified:false;client_status_read:false};
  backup_engine_integrated: false; backup_repository_verified: false;
  client_backups_verified: false; restore_verified: false; privileged_actions: false;
  note: string;
};
export type VirtualisationStatus = {
  available:boolean;source:'local_dpkg_systemd_read_only';scope:'qemu_libvirt_host_only';data_simulated:false;
  packages:Record<'qemu-system-x86'|'qemu-utils'|'libvirt-daemon-system'|'libvirt-clients'|'virt-install',
    {status:'installed'|'not_installed'|'unavailable';version:string|null}>;
  qemu:{status:'installed'|'partial'|'not_installed'|'unavailable';version:string|null;binary_present:boolean};
  libvirt:{status:'installed'|'partial'|'not_installed'|'unavailable';version:string|null;virsh_present:boolean;
    service_state:'active'|'inactive'|'failed'|'not_installed'|'unavailable';service_unit:string|null};
  kvm_device:'present'|'not_present'|'unavailable';architecture:string|null;install_supported:boolean;
  guest_management_available:boolean;
  guests:{status:'available'|'partial'|'not_ready'|'unavailable';count:number|null;truncated:boolean;
    items:Array<{uuid:string;name:string;state:'running'|'blocked'|'paused'|'shutdown'|'shut_off'|'crashed'|'suspended'|'shutting_down';vcpus:number|null;memory_mib:number|null}>};
  guest_lifecycle_verified:false;
};
export type UrBackupLinuxEnrollment = {
  api_version:'v1'; source:'nexus_one_time_urbackup_enrollment'; token:string;
  nexus_url:string; tls_fingerprint:string; client_name:string;
  urbackup_server:string; urbackup_port:number; expires_epoch:number;
};
export type UrBackupClientsReply = {
  api_version:'v1'; source:'urbackup_authenticated_status_api'; scope:'local_urbackup_status_only';
  data_simulated:false; observed_epoch:number; authenticated:true;
  client_count:number; credentials_stored:false; client_ips_included:false;
  restore_verified:false; privileged_actions:false; note:string;
  clients:Array<{id:number;name:string;online:boolean|null;last_file_backup_epoch:number|null;
    last_image_backup_epoch:number|null;file_status:'reported_ok'|'reported_not_ok'|'unknown';
    image_status:'reported_ok'|'reported_not_ok'|'unknown'}>;
};
export type UrBackupJobDiagnosticReply = {
  api_version:'v1';
  source:'urbackup_authenticated_logs_list';
  scope:'selected_client_file_job_log_counts_only';
  data_simulated:false;
  client_id:number; client_name:string; observed_epoch:number;
  log_window_limited:true;
  diagnostic_state:'warnings_observed'|'no_matching_warnings_in_window';
  job_warnings:Array<{job_log_id:number;kind:'full_file'|'incremental_file';
    errors:number; warnings:number;severity:'errors_reported'|'warnings_reported';
    raw_messages_read:false;backup_completed:false;restore_verified:false}>;
  raw_messages_read:false;raw_paths_included:false;credentials_stored:false;
  backup_completed:false;restore_verified:false;note:string;
};
export type UrBackupFileHistoryReply = {
  api_version:'v1';
  source:'urbackup_status_and_lastacts';
  scope:'selected_client_recent_file_activity_only';
  data_simulated:false;
  client_id:number;client_name:string;observed_epoch:number;
  client_online:boolean|null;
  last_file_backup_epoch:number|null;
  last_file_status:'reported_ok'|'reported_not_ok'|'unknown';
  last_file_issue_count:number|null;
  activity_window_limited:true;
  recent_file_records:Array<{record_id:number;
    kind:'full_file'|'incremental_file';
    size_bytes:number|null;duration_seconds:number|null;
    result:'provider_recorded';restore_verified:false}>;
  warning_codes:Array<'client_offline'|'no_file_backup_reported'|
    'last_file_backup_old'|'provider_file_warning'|'file_result_unknown'|
    'provider_issues_nonzero'|'no_recent_file_activity_in_window'>;
  backup_integrity_verified:false;restore_verified:false;
  credentials_stored:false;note:string;
};
export type UrBackupFileProgressReply = {
  api_version: 'v1';
  source: 'urbackup_authenticated_progress_api';
  scope: 'selected_client_file_actions_only';
  data_simulated: false;
  client_id: number;
  client_name: string;
  observed_epoch: number;
  progress_state: 'active_file_actions' | 'none_reported';
  actions: Array<{action_id: number;kind: 'full_file' | 'incremental_file';percent:number|null}>;
  backup_completed: false;
  restore_verified: false;
  credentials_stored: false;
  note: string;
};
export type UrBackupStartFileReply = {
  api_version: 'v1';
  source: 'urbackup_start_backup_api';
  scope: 'one_client_full_file_only';
  data_simulated: false;
  client_id: number;
  client_name: string;
  requested_type: 'full_file';
  request_state: 'accepted_unverified' | 'rejected' | 'outcome_unknown';
  backup_completed: false;
  restore_verified: false;
  credentials_stored: false;
  note: string;
};
export type BackupTargets = {api_version:'v1';source:'linux_mountinfo_statvfs_read_only';
  scope:'nexus_host_local_mounts'; sampled_at:string;data_simulated:false;
  status:'available'|'incomplete';candidate_count:number;repository_status:'not_configured';
  smb_status:'not_configured';privileged_actions:false;note:string;
  mounts:Array<{mountpoint:string;filesystem:string;device:string;
    capacity_bytes:number|null;available_bytes:number|null;
    status:'candidate_unverified'|'not_recommended';reasons:string[];
    mount_scope:'nexus_core_process_namespace';
    eligible_for_automated_backup:false;operator_must_verify_independent_disk:true}>};
export type RedactedDiagnostics = { format: 'nexus-redacted-support-bundle-v1'; contains_secrets: false;
  contains_network_identifiers: false; telemetry: HostTelemetry; generated_at: string };


export type SetupAction = 'hostname'|'network-review'|'backup-review'|'rdp-install'|'rdp-enable'|'rdp-disable'|'gnome-rdp-install'|'gnome-rdp-prepare'|'gnome-rdp-enable'|'gnome-rdp-disable'|'power-always-on'|'power-allow-os-sleep'|'wol-enable'|'wol-disable'|'hardware-profile'|'hardware-governor'|'smart-install'|'smart-enable'|'smart-disable'|'docker-install'|'docker-engine-start'|'docker-sample-up'|'docker-sample-update'|'docker-sample-restart'|'docker-sample-stop'|'docker-sample-remove'|'music-install'|'music-enable'|'music-disable'|'music-restart'|'music-library-set'|'music-rescan'|'music-sharing-enable'|'music-sharing-disable'|'vm-host-install'|'vm-host-enable'|'vm-start'|'vm-shutdown'|'smb-enable'|'smb-disable'|'storage-format-arm'|'storage-format-commit'|'storage-drive-arm'|'storage-drive-commit'|'cloudflare-hostname'|'cloudflare-disable'|'finish'|'urbackup-install'|'mergerfs-install'|'system-update-check'|'system-update-review'|'system-update-apply'|'system-update-package-apply'|'system-update-rollback-review'|'system-update-rollback-apply'|'system-reboot';
export const SESSION_SETUP_ACTIONS: ReadonlySet<SetupAction> = new Set<SetupAction>(['hostname','rdp-install','gnome-rdp-install','power-always-on','power-allow-os-sleep','wol-enable','wol-disable','hardware-profile','hardware-governor','smart-install','smart-enable','smart-disable','docker-install','docker-engine-start','docker-sample-up','docker-sample-update','docker-sample-restart','docker-sample-stop','docker-sample-remove','music-install','music-enable','music-disable','music-restart','music-library-set','music-rescan','music-sharing-enable','music-sharing-disable','urbackup-install','mergerfs-install','vm-host-install','vm-host-enable','vm-start','vm-shutdown','smb-enable','smb-disable','system-update-check','system-update-review','system-update-apply','system-reboot']);
export type SetupJob = {action:SetupAction;state:'running'|'completed'|'failed'|'interrupted';started:number;message:string};
export type StorageFormatAuthorization = {version:1;created_epoch:number;expires_epoch:number;layout:'independent'|'mergerfs';plan:{source:'nexus_storage_format_preflight';data_simulated:false;filesystem:'ext4'|'xfs';stable_ids:string[];confirmation_phrase:string;targets:Array<{stable_id:string;model:string;path:string;size_bytes:number;major_minor:[number,number];old_layout:string}>;plan_sha256:string}};
export type DriveExtenderOperation = 'import'|'pool'|'allocation'|'recover';
export type DriveExtenderPlan = {source:'nexus_drive_extender_plan';schema_version:1;operation:DriveExtenderOperation;
  request:Record<string,unknown>;nonce:string;created_epoch:number;observations:Record<string,unknown>;
  plan_sha256:string;confirmation_phrase:string};
export type DriveExtenderAuthorization = {version:1;created_epoch:number;expires_epoch:number;
  operation:DriveExtenderOperation;plan:DriveExtenderPlan};
export type DriveExtenderStatus = {source:'nexus_drive_extender_status';data_simulated:false;
  state:'not_configured'|'ready'|'degraded'|'invalid';valid:boolean;errors:string[];
  drives:Array<{stable_id:string;model:string;filesystem:'ext4'|'xfs';filesystem_uuid:string;
    mountpoint:string;size_bytes:number|null;available_bytes:number|null;valid:boolean;status:string}>;
  pool:{mountpoint:string;active:boolean;mounted:boolean;unit_valid:boolean;members:string[];
    valid:boolean;status:'ready'|'degraded'}|null;
  allocations:Record<string,{path:string;target:string;service_user:string;owner:string|null;valid:boolean;status:string}>;
  recovery:{snapshots:Array<{snapshot_id:string;created_epoch:number;operation:string}>}};
export type UnitState = {load:string;active:string;enabled:string};
export type MusicServerStatus = {available:boolean;source:'nexus_owntone_adapter';data_simulated:false;scope:'optional_owntone_loopback_or_private_lan_daap';
  supported_for_install:boolean;install_available:boolean;managed:boolean;installed:boolean;enabled:boolean;state:string;
  distribution:string|null;architecture:string|null;package_version:string|null;service:UnitState;
  api:{state:string;version:string|null};configured_listener:string|null;
  service_announcements:{daap:boolean;web:false;rsp:false}|null;
  lan_addresses:Array<{address:string;interface:string;prefix_length:number}>;
  sharing:{enabled:boolean;state:'disabled'|'configured'|'address_unavailable'|'review_required'|'not_installed';
    address:string|null;interface:string|null;name:string|null;daap_password:string|null;avahi:string;
    discovery:'not_configured'|'configured_unverified'|'unavailable'};
  library_configured:boolean;
  library:{state:'not_configured'|'source_unavailable'|'service_stopped'|'review_required'|'unavailable'|'indexed'|'scanning';
    path:string|null;filesystem:string|null;tracks:number|null;artists:number|null;albums:number|null;
    updating:boolean|null;updated_at:string|null};
  package_source:string|null;download_name:string|null;note:string};
export type SmbManagementStatus = {available:boolean;source:'nexus_smb_runtime';data_simulated:false;
  status:'active'|'inactive'|'unverified'|'unavailable';active:boolean|null;configured:boolean|null;
  shares:string[];network_exposure:'configured_private_bind'|'none'|'unverified';
  filesystem_access_verified:false;backup_restore_verified:false;note:string};
export type ApplicationsStatus = {available:boolean; supported_for_install:boolean; install_available:boolean; distribution:string|null;
  engine:{installed:boolean;cli_version:string|null;server_version:string|null;service:UnitState};
  compose:{available:boolean;version:string|null};
  sample:{configured:boolean;state:string;health:string|null;cpu_percent:number|null;
    memory_used_bytes:number|null;memory_limit_bytes:number|null;persistent_data_bytes:number|null};
  published_address:string|null;persistent_data_path:string|null;data_simulated:false;
  docker_socket_accessible_to_web_process:false;docker_group_membership_added:false;note:string;music:MusicServerStatus;smb:SmbManagementStatus};
export type CloudflareTunnelStatus = {state:'not_configured'|'hostname_enabled'|'review_required';hostname:string|null;access_required:boolean;access_operator_confirmed:boolean;access_verified:false;connector:UnitState};
export type HealthCertificate = {state:string;not_before:number|null;not_after:number|null;days_remaining:number|null;fingerprint:string|null};
export type SystemHealth = {core?:{ready:boolean;unit:UnitState & {result?:string|null;exit_status?:string|null};api:{state:string;schema_version:number|null}};clock:{epoch:number;plausible:boolean;synchronized:boolean|null;ntp_active:boolean|null;ntp_available:boolean|null;rtc:string|null;timezone:string|null};units:Record<string,UnitState>;lan:{address:string;network:string;interface:string}|null;lan_state:string;port:number|null;hostnames:string[];certificates:Record<string,HealthCertificate>;listeners:string[]|null;rdp_pin_matches:boolean;client_login_verified:false};
export type PowerStatus = {sleep:{requested:'always_on'|'os_policy'|'review_required';effective:Record<string,boolean|null>;masked_targets:Record<string,boolean|null>;blocked:boolean;actual_suspend_tested:false};wol:{interfaces:{interface:string;kind:'wired'|'wifi';magic_supported:boolean|null;driver_mode:string|null;profile_mode:string|null;configurable:boolean}[];ethtool_installed:boolean;networkmanager_installed:boolean;truncated:boolean;wake_verified:false}};
export type HardwareReport = {
  performance:{
    cpu:{model:string|null;vendor:string|null;logical_cpus:number|null;online:string|null;amd_pstate:string|null;intel_pstate:string|null;boost:boolean|null;intel_turbo:boolean|null};
    policies:{policy:string;cpus:string|null;driver:string|null;governor:string|null;available:string[];current_khz:number|null;hardware_khz:number|null;min_khz:number|null;max_khz:number|null;hardware_min_khz:number|null;hardware_max_khz:number|null;epp:string|null;epp_available:string[];boost:boolean|null}[];
    policies_truncated:boolean;os_profiles:{state:string;active:string|null;available:{name:string;drivers:Record<string,string>;degraded:string|null}[];placeholder_only:boolean;service:Record<string,string|null>};
    governor_options:string[];governor_blocked_reason:string|null;governor_persistent:false;
  };
  platform:{device:string;current:string|null;available:string[]}[];
  firmware:Record<string,string|null>;kernel:string;
  memory:{total_bytes:number|null;available_bytes:number|null;swap_total_bytes:number|null;swap_free_bytes:number|null};
  sensors:{device:string;label:string;kind:'temp'|'fan';value:number}[];sensors_truncated:boolean;
  graphics:{device:string;vendor_id:string|null;device_id:string|null;driver:string|null;busy_percent:number|null;reported_vram_bytes:number|null;reported_vram_used_bytes:number|null;power_level:string|null}[];
  storage:{device:string;model:string|null;size_bytes:number|null;rotational:boolean|null;readonly:boolean|null;scheduler:string|null}[];
  network:{device:string;driver:string|null;state:string|null;speed_mbps:number|null;duplex:string|null;carrier:boolean|null}[];
  power_sources:{device:string;type:string|null;online:boolean|null;status:string|null;capacity_percent:number|null}[];
  actual_benchmark_tested:false;
};
export type MaintenanceRow = {action:'install'|'configure'|'remove';package:string;old:string|null;new:string|null;arch:string|null};
export type AptMaintenancePlan = {source:'nexus_apt_simulation_v2';data_simulated:false;operation:'repair'|'upgrade'|'autoremove';plan_id:string;expires_epoch:number;blockers:string[];rows:MaintenanceRow[]};
export type SuiteUpdatePlan = {source:'nexus_local_suite_update_v1';data_simulated:false;operation:'nexus-suite-update'|'nexus-suite-rollback';archive_role:'upload'|'rollback';archive_sha256:string;candidate_version:string;installed_version:string;plan_id:string;expires_epoch:number;blockers:string[];rows:MaintenanceRow[]};
export type MaintenancePlan = AptMaintenancePlan|SuiteUpdatePlan;
export type SuiteUpdateStatus = {source:'nexus_uploaded_deb_archive_v1';installed_version:string|null;current_archive_version:string|null;rollback_version:string|null;rollback_available:boolean;archive_state:'none'|'present'|'invalid';publisher_signature_verified:false};
export type MaintenanceReply = {ok:true;hostname:string;job:SetupJob|null;maintenance:{version:2;state:'idle'|'running'|'completed'|'failed'|'interrupted'|'reboot_pending';stage:string;message:string;checked_epoch:number|null;reboot_required:boolean|null;workload_blockers:string[]|null;plan:MaintenancePlan|null;suite_update?:SuiteUpdateStatus}};
export type OptionalPackageStatus = {available:boolean;package_status:string;version:string|null;install_available:boolean;service_status?:string};
export type SetupStatus = {ok:true;hostname:string;
  urbackup?:OptionalPackageStatus;mergerfs?:OptionalPackageStatus;
  progress:{version:1;finished:boolean;network_review:{interface:string;mode:string;applied:false;note:string}|null;
    backup_review:{selected_mountpoint:string;minimum_free_gib:number;observed_available_bytes:number|null;status:string;warnings:string[];changes_performed:false;eligible_for_automated_backup:false}|null;job:SetupJob|null};
  network:{available:boolean;interfaces:{name:string;state:string;addresses:string[];default_gateway:string|null}[]};
  rdp:{state:'busy'|'unmanaged'|'not_installed'|'disabled'|'active_loopback'|'active_lan'|'review_required';managed:boolean;unit:UnitState;listeners:string[];client_login_verified:false;certificate_fingerprint?:string;lan_address?:string|null;lan_subnet?:string|null};
  gnome_rdp?:{gnome:boolean;installed?:boolean;nft_available?:boolean;managed?:boolean;prepared?:boolean;guard_verified?:boolean;state:string;unit?:string;port?:number|null;credentials_configured?:boolean;certificate_fingerprint?:string|null;lan_address?:string|null;lan_subnet?:string|null;client_login_verified:false};
  health?:SystemHealth|null; applications:ApplicationsStatus; virtualisation?:VirtualisationStatus;
  storage_format_authorization?:StorageFormatAuthorization|null;
  drive_extender?:DriveExtenderStatus;drive_extender_authorization?:DriveExtenderAuthorization|null;
  power?:PowerStatus|null;
  smart:{tools_installed:boolean;timer:UnitState};cloudflare:CloudflareTunnelStatus;storage_approved:false;client_login_verified:false};

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly code: string) {
    super(status === 0 ? 'Connection to the local HTTPS service failed' : `${code} (${status})`);
  }
}

const ROOT = '/api/v1/';
async function request<T>(path: string, method: 'GET' | 'POST' = 'GET', body?: object, csrf?: string): Promise<T> {
  if (!/^[A-Za-z0-9/_-]+$/.test(path) || path.startsWith('/') || path.includes('//') || path.includes('..')) {
    throw new ApiError(0, 'invalid_api_path');
  }
  const headers: Record<string, string> = { 'Accept': 'application/json' };
  if (method === 'POST') headers['Content-Type'] = 'application/json';
  if (csrf) headers['X-CSRF-Token'] = csrf;
  let response: Response;
  try {
    response = await fetch(ROOT + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'same-origin', cache: 'no-store', redirect: 'error'
    });
  } catch { throw new ApiError(0, 'connection_error'); }
  const responseBody: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const code = responseBody && typeof responseBody === 'object' && 'error' in responseBody
      ? String((responseBody as { error: unknown }).error) : 'service_unavailable';
    throw new ApiError(response.status, code);
  }
  return responseBody as T;
}
export const api = {
  status: () => request<AuthStatus>('auth/status'),
  me: () => request<Me>('auth/me'),
  setupStatus: () => request<SetupStatus>('admin/setup/status'),
  maintenanceStatus: () => request<MaintenanceReply>('admin/maintenance/status'),
  hardwareStatus: () => request<{ok:true;hardware:HardwareReport}>('admin/hardware/status'),
  setupAction: (csrf:string, action:SetupAction, args:Record<string,string|number>, current_password:string, confirmation=action.toUpperCase()) =>
    request<{ok:true;job:SetupJob}>('admin/setup/action','POST',{action,arguments:args,confirm:confirmation,current_password},csrf),
  uploadServerUpdate: async (csrf:string, file:File, current_password:string) => {
    const bytes = new TextEncoder().encode(current_password);
    let binary = '';
    for (let offset=0; offset<bytes.length; offset+=0x8000) {
      binary += String.fromCharCode(...bytes.subarray(offset,offset+0x8000));
    }
    let response:Response;
    try {
      response = await fetch(ROOT+'admin/maintenance/update-upload', {
        method:'POST',
        headers:{'Accept':'application/json','Content-Type':'application/zip',
          'X-CSRF-Token':csrf,'X-Nexus-Current-Password':btoa(binary)},
        body:file,credentials:'same-origin',cache:'no-store',redirect:'error'
      });
    } catch { throw new ApiError(0,'connection_error'); }
    const responseBody:unknown = await response.json().catch(()=>null);
    if (!response.ok) {
      const code = responseBody && typeof responseBody === 'object' && 'error' in responseBody
        ? String((responseBody as {error:unknown}).error) : 'service_unavailable';
      throw new ApiError(response.status,code);
    }
    return responseBody as {ok:true;job:SetupJob};
  },
  enroll: (username: string, password: string, bootstrap: string) => request<{ status: string }>('auth/enroll', 'POST', { username, password, bootstrap }),
  login: (username: string, password: string) => request<{ status: string }>('auth/login', 'POST', { username, password }),
  logout: (csrf: string) => request<{ status: string }>('auth/logout', 'POST', {}, csrf),
  password: (csrf: string, current_password: string, new_password: string) => request<{ status: string }>('auth/password', 'POST', { current_password, new_password }, csrf),
  capabilities: () => request<CapabilitiesReply>('private/capabilities'),
  metrics: () => request<HostTelemetry>('private/metrics'),
  buildInfo: () => request<InstalledBuild>('private/build'),
  linuxClientDownload: () => request<LinuxClientPackageInfo>('private/linux-client'),
  disks: () => request<DiskInventory>('private/disks'),
  backupTargets: () => request<BackupTargets>('private/backup/targets'),
  urbackupStatus: () => request<UrBackupStatus>('private/backup/urbackup'),
  urbackupClients: (csrf:string,username:string,password:string) =>
    request<UrBackupClientsReply>('private/backup/urbackup/clients','POST',{username,password},csrf),
  urbackupCreateLinuxEnrollment: (csrf:string,payload:{username:string;password:string;
      client_name:string;urbackup_server:string;urbackup_port:number;
      current_password:string;confirmation:string}) =>
    request<UrBackupLinuxEnrollment>('private/backup/urbackup/enroll-linux-client','POST',payload,csrf),
  urbackupJobDiagnostics: (csrf:string,username:string,password:string,
                            client_id:number,client_name:string) =>
    request<UrBackupJobDiagnosticReply>('private/backup/urbackup/diagnostics','POST',
      {username,password,client_id,client_name},csrf),
  urbackupFileHistory: (csrf:string,username:string,password:string,
                         client_id:number,client_name:string) =>
    request<UrBackupFileHistoryReply>('private/backup/urbackup/history','POST',
      {username,password,client_id,client_name},csrf),
  urbackupFileProgress: (csrf:string,username:string,password:string,
                         client_id:number,client_name:string) =>
    request<UrBackupFileProgressReply>('private/backup/urbackup/progress','POST',
      {username,password,client_id,client_name},csrf),
  urbackupInspectManagement: (csrf:string,username:string,password:string,
      client_id:number,client_name:string,client_os:'windows'|'linux') =>
    request<UrBackupManagementInspection>('private/backup/urbackup/inspect-management','POST',
      {username,password,client_id,client_name,client_os},csrf),
  urbackupSaveManagement: (csrf:string,username:string,password:string,
      client_id:number,client_name:string,client_os:'windows'|'linux',
      schedule:'standard'|'daily'|'frequent',
      retention:'keep'|'compact'|'balanced'|'extended',
      exclusions:'keep'|'none'|'temporary'|'developer',
      expected_revision:string,confirmation:string) =>
    request<UrBackupManagementSaved>('private/backup/urbackup/save-management','POST',
      {username,password,client_id,client_name,client_os,schedule,retention,exclusions,
       expected_revision,confirmation},csrf),
  urbackupConfigureSchedule: (csrf:string,username:string,password:string,
      client_id:number,client_name:string,client_os:'windows'|'linux',
      backup_mode:'files'|'windows_image'|'both',
      schedule:'standard'|'daily'|'frequent',confirmation:string) =>
    request<UrBackupScheduleReply>('private/backup/urbackup/configure-schedule','POST',
      {username,password,client_id,client_name,client_os,backup_mode,schedule,confirmation},csrf),
  urbackupStartFile: (csrf:string,username:string,password:string,client_id:number,
                     client_name:string,confirmation:string) =>
    request<UrBackupStartFileReply>('private/backup/urbackup/start-file','POST',
      {username,password,client_id,client_name,confirmation},csrf),
  smbStatus: () => request<SmbServiceStatus>('private/smb/status'),
  diagnostics: () => request<RedactedDiagnostics>('private/diagnostics'),
  networkLive: () => request<NetworkLive>('private/network/live'),
  networkHistory: (period: '24h'|'7d') => request<NetworkHistory>(`private/network/history/${period}`),
  users: () => request<{ users: UserRecord[] }>('admin/users'),
  events: () => request<{ events: ActivityRecord[]; immutable: boolean }>('admin/audit'),
  createViewer: (csrf: string, username: string, password: string) => request<{ status: string }>('admin/users', 'POST', { username, password, role: 'viewer' }, csrf),
  revokeViewer: (csrf: string, username: string) => {
    if (!/^[A-Za-z][A-Za-z0-9_.-]{2,31}$/.test(username)) return Promise.reject(new ApiError(0, 'invalid_username'));
    return request<{ status: string }>(`admin/users/${username}/revoke`, 'POST', {}, csrf);
  }
};

export type Confidence = 'available' | 'unverified' | 'unavailable' | 'unknown';
export function confidence(cap: Capability | undefined): Confidence {
  if (!cap) return 'unknown';
  if (cap.state === 'ready_local_api' && cap.data_verified) return 'available';
  if (cap.state === 'detected_unverified') return 'unverified';
  if (cap.state === 'not_integrated' || cap.state === 'not_connected') return 'unavailable';
  return 'unknown';
}
export function capabilityLabel(cap: Capability | undefined): string {
  if (!cap) return 'Status unknown';
  if (cap.state === 'ready_local_api') return cap.data_verified ? 'Local API responding' : 'Unverified';
  if (cap.state === 'detected_unverified') return 'Detected · not recovery-tested';
  if (cap.state === 'not_integrated') return 'Not integrated';
  if (cap.state === 'not_connected') return 'Not connected';
  return 'State unknown';
}
