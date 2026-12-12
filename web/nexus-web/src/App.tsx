import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import {
  api, ApiError, confidence, capabilityLabel,
  type ActivityRecord, type Capability, type Me, type UserRecord, type HostTelemetry, type NetworkLive, type NetworkHistory, type DiskInventory, type BackupTargets, type SmbServiceStatus, type SmbManagementStatus, type InstalledBuild, type UrBackupStatus, type UrBackupClientsReply, type SetupAction, type SetupJob, type SetupStatus, type VirtualisationStatus
} from './api';
import { reviewObservedTarget } from './backupReview';
import ServerSetup from './ServerSetup';
import MaintenancePage from './MaintenancePage';
import WindowsFirstBackup from './WindowsFirstBackup';
import BackupPolicyWizard from './BackupPolicyWizard';
import BackupManagementPanel from './BackupManagementPanel';
import BackupFleetOverview from './BackupFleetOverview';
import LinuxClientEnrollment from './LinuxClientEnrollment';
import { buildBackupFleetOverview } from './backupFleetOverview';
import GlassIcon from './GlassIcon';
import ServerClock from './ServerClock';
import { addHostPoint, trendPath, observedPercent, gpuKey, buildLabel, cpuTeam, type HostPoint } from './hostReadings';

type Page = 'overview' | 'backups' | 'recovery' | 'storage' | 'network' | 'apps' | 'components' | 'virtualisation' | 'users' | 'settings' | 'server-setup' | 'shares';
type IconName = 'grid' | 'backup' | 'recovery' | 'storage' | 'network' | 'app' | 'vm' | 'users' | 'settings' | 'shield' | 'logout' | 'refresh' | 'lock' | 'moon' | 'sun' | 'alert' | 'check' | 'clock' | 'arrow' | 'server' | 'sparkles' | 'cpu' | 'memory' | 'gpu';
const PAGES: { id: Page; name: string; icon: IconName; group: string }[] = [
  { id: 'overview', name: 'Server overview', icon: 'grid', group: 'CONSOLE' },
  { id: 'backups', name: 'Computer backups', icon: 'backup', group: 'PROTECTION' },
  { id: 'recovery', name: 'Recovery centre', icon: 'recovery', group: 'PROTECTION' },
  { id: 'storage', name: 'Drive Extender', icon: 'storage', group: 'STORAGE' },
  { id: 'shares', name: 'Shared folders', icon: 'storage', group: 'STORAGE' },
  { id: 'network', name: 'Network insights', icon: 'network', group: 'SERVER' },
  { id: 'apps', name: 'Applications', icon: 'app', group: 'SERVER' },
  { id: 'components', name: 'Components & maintenance', icon: 'server', group: 'SERVER' },
  { id: 'virtualisation', name: 'Virtual machines', icon: 'vm', group: 'SERVER' },
  { id: 'users', name: 'User accounts', icon: 'users', group: 'SETTINGS' },
  { id: 'server-setup', name: 'Server setup', icon: 'server', group: 'SETTINGS' },
  { id: 'settings', name: 'My account', icon: 'settings', group: 'SETTINGS' }
];
const CAPABILITY_BY_PAGE: Partial<Record<Page, string>> = {
  backups: 'backup', recovery: 'recovery', storage: 'storage', network: 'network_flows', apps: 'applications', virtualisation: 'virtualisation'
};
const MODULE_COPY: Record<string, { title: string; summary: string; milestone: string; details: string[] }> = {
  backup: { title: 'Automatic computer backups', summary: 'Your future backup hub for Windows, Debian, Ubuntu, Fedora, Arch and macOS.', milestone: 'B012–B017', details: ['UrBackup server and client enrolment', 'File restores and retention policies', 'Windows image backup validation'] },
  recovery: { title: 'Bare-metal recovery', summary: 'Network and USB recovery with explicit restore verification.', milestone: 'B018–B021', details: ['netboot.xyz and iPXE boot options', 'Linux ReaR recovery profiles', 'Tested blank-disk restore evidence'] },
  storage: { title: 'Drive Extender & Guardian', summary: 'Mixed-capacity drive pooling and per-folder protection targets.', milestone: 'B022–B031', details: ['mergerfs drive pooling and balancing', 'Guardian 1×, 2× and 3× folder policies', 'Verified replicas and disk-loss simulations'] },
  network_flows: { title: 'Network insights', summary: 'Understand host traffic and optional whole-LAN network flows.', milestone: 'B009 / B036', details: ['Live interface RX/TX', 'Historic traffic and data retention', 'Optional gateway source and destinations'] },
  applications: { title: 'Component status', summary: 'Check installed and running Nexus services and optional server components.', milestone: 'B032–B034', details: ['Docker and OwnTone controls', 'UrBackup package and service status', 'QEMU, libvirt and KVM prerequisites'] },
  virtualisation: { title: 'Virtual machines', summary: 'Install the virtualisation host and manage existing libvirt guests.', milestone: 'B034', details: ['Create and configure guests', 'Protected browser console', 'Verified VM backup and restore'] }
};

function Icon({ name, size = 19 }: { name: IconName; size?: number }) {
  const common = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  const paths: Record<IconName, ReactNode> = {
    grid: <><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/></>,
    backup: <><path d="M4 7v-3h16v5M4 12v8h16v-8"/><path d="M7 11h10M12 6v10m-3-3 3 3 3-3"/></>,
    recovery: <><path d="M4 12a8 8 0 1 1 2.4 5.7M4 17v-5h5"/><path d="M12 7v5l4 2"/></>,
    storage: <><rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M11 6.5h7M11 17.5h7"/></>,
    network: <><circle cx="12" cy="4" r="2"/><circle cx="4" cy="19" r="2"/><circle cx="20" cy="19" r="2"/><path d="M12 6v7M12 13 4 17M12 13l8 4"/></>,
    app: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><path d="M15 17h6M18 14v6"/></>,
    vm: <><rect x="2.5" y="4" width="19" height="14" rx="2"/><path d="M8 21h8m-4-3v3M7 10l3 3-3 3m5 0h5"/></>,
    users: <><circle cx="9" cy="8" r="3"/><path d="M3 21v-2a6 6 0 0 1 12 0v2M17 5a3 3 0 0 1 0 6M19 14a5 5 0 0 1 3 5v2"/></>,
    settings: <><circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3m-3.5-7.5-2 2m-9 9-2 2m0-13 2 2m9 9 2 2"/></>,
    shield: <><path d="M12 2 4 6v6c0 5 3.3 8.2 8 10 4.7-1.8 8-5 8-10V6z"/><path d="m9 12 2 2 4-4"/></>,
    logout: <><path d="M9 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4M16 17l5-5-5-5m5 5H9"/></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 9a7 7 0 0 1 12-2L20 12M4 12l2.5 5a7 7 0 0 0 12-2"/></>,
    lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/></>,
    moon: <path d="M20 14a8 8 0 0 1-10-10A8 8 0 1 0 20 14z"/>,
    sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4"/></>,
    alert: <><path d="m12 3 10 18H2z"/><path d="M12 9v5m0 3v.1"/></>,
    check: <path d="m5 12 5 5L20 7"/>, clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/></>,
    arrow: <path d="M5 12h14m-6-6 6 6-6 6"/>,
    server: <><rect x="3" y="3" width="18" height="8" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 7h.01M7 18h.01"/></>,
    cpu: <><rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9" y="9" width="6" height="6" rx=".5"/><path d="M9 3v3m6-3v3M9 18v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3"/></>,
    memory: <><rect x="3" y="6" width="18" height="11" rx="2"/><path d="M6 17v3m4-3v3m4-3v3m4-3v3M7 9v5m5-5v5m5-5v5"/></>,
    gpu: <><rect x="3" y="5" width="18" height="13" rx="2"/><circle cx="10" cy="11.5" r="3.5"/><path d="M15 9h3m-3 4h3M6 18v3m4-3v3m4-3v3"/></>,
    sparkles: <><path d="m12 2 2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z"/></>
  };
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" {...common}>{paths[name]}</svg>;
}

function Status({ cap }: { cap?: Capability }) {
  const state = confidence(cap);
  return <span className={`status status-${state}`}><span className="status-dot"/>{capabilityLabel(cap)}</span>;
}
function Tile({ children, className = '', id }: { children: ReactNode; className?: string; id?: string }) {
  return <section id={id} className={`tile ${className}`}>{children}</section>;
}
type ComponentTone = 'good'|'attention'|'bad'|'unknown'|'planned';
function ComponentSummaryCard({name,state,detail,tone,action,onAction}:{name:string;state:string;detail:string;tone:ComponentTone;action?:string;onAction?:()=>void}) {
  return <section className="component-summary-card">
    <div className="component-summary-heading"><strong>{name}</strong><span className={`component-state component-state-${tone}`}>{state}</span></div>
    <small>{detail}</small>
    {action&&onAction&&<button type="button" className="text-action" onClick={onAction}>{action}<Icon name="arrow" size={13}/></button>}
  </section>;
}
function ErrorMessage({ message }: { message: string | null }) {
  return message ? <div className="error-note" role="alert"><Icon name="alert" size={17}/><span>{message}</span></div> : null;
}
function timeLabel(date: Date | null) { return date ? new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(date) : 'Not checked'; }

function Login({ onLogin }: { onLogin: (username: string, password: string) => Promise<void> }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setWorking(true); setError(null);
    try { await onLogin(username, password); setPassword(''); }
    catch (err) { setError(err instanceof ApiError && err.status === 429 ? 'Too many attempts. Try again later.' : 'Login failed. Check your credentials and local service.'); }
    finally { setWorking(false); }
  }
  return <main className="auth-screen"><div className="auth-shell"><div className="auth-art" aria-hidden="true"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="emblem"><Icon name="sparkles" size={66}/></div><div className="auth-art-copy">YOUR HOME SERVER.<br/><strong>REIMAGINED.</strong></div><p>Backup. Protect. Recover.<br/>Everything, in one place.</p></div>
    <div className="auth-form-col"><div className="brand auth-brand"><span className="brand-mark"><Icon name="sparkles"/></span><span>NEXUS<span className="brand-separator">/</span><small>CONSOLE</small></span></div>
      <div className="auth-title"><span className="eyebrow">LOCAL SECURE ACCESS</span><h1>Welcome home.</h1><p>Sign in to manage your Nexus home server.</p></div>
      <form className="login-form" onSubmit={submit}><label htmlFor="username">Username</label><input id="username" autoComplete="username" required maxLength={32} value={username} onChange={e=>setUsername(e.target.value)} autoFocus/>
        <label htmlFor="password">Password</label><input id="password" type="password" autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)}/>
        <ErrorMessage message={error}/><button className="btn btn-primary login-button" disabled={working} type="submit"><Icon name="lock" size={18}/>{working ? 'Signing in…' : 'Sign in securely'}<Icon name="arrow" size={16}/></button></form>
      <p className="auth-foot"><Icon name="shield" size={17}/> Secured by local HTTPS · No cloud account required</p>
    </div></div></main>;
}
function RemoteDesktopGuide() {
  return <div className="notice"><div><strong>Optional Debian remote desktop (RDP)</strong><p>In Server setup → Optional services, install and enable Remote Desktop for an existing Debian user. With the default private LAN configuration, connect directly to the displayed server address on TCP/3389. RDP remains disabled until explicitly enabled. Verify its TLS certificate fingerprint before signing in.</p><p className="small-muted">RDP uses a separate XFCE desktop session. The Nexus owner account is not a Linux login.</p></div></div>;
}

function Setup({ onComplete }: { onComplete: () => void }) {
  const [step, setStep] = useState(1);
  const [bootstrap, setBootstrap] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [repeat, setRepeat] = useState('');
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string|null>(null);
  async function enroll(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setError(null);
    if (password !== repeat) { setError('Passwords do not match.'); return; }
    setWorking(true);
    try {
      await api.enroll(username, password, bootstrap);
      setStep(3);
    } catch {
      setError('Owner setup refused. Check the code, username and password. If the code expired, rerun sudo nexus-suite-setup. If an owner already exists, refresh to sign in.');
    } finally {
      setBootstrap(''); setPassword(''); setRepeat(''); setWorking(false);
    }
  }
  return <main className="auth-screen"><div className="setup-card tile setup-wizard">
    <div className="big-icon"><Icon name={step===3?'check':'lock'} size={32}/></div>
    <span className="eyebrow">FIRST-RUN CONFIGURATION · STEP {step} OF 3</span>
    <h1>Set up your Nexus.</h1>
    {step===1?<><h2>Connect securely</h2><p>Run <code>sudo nexus-suite-setup</code> on the server or click Nexus Setup on its desktop. Verify the HTTPS fingerprint displayed in that terminal before continuing.</p>
      <p className="small-muted">From another computer on the same private subnet, open the printed direct HTTPS URL (default port 8768). An SSH tunnel is only a fallback when local-only mode is selected. Never forward the management port to the internet.</p>
      <button className="btn btn-primary" onClick={()=>setStep(2)}>Continue to owner setup <Icon name="arrow"/></button>
      <p><button className="text-action" onClick={()=>window.location.reload()}>Check setup status</button></p></>
    :step===2?<><h2>Create your owner account</h2><form className="field-form" onSubmit={enroll}>
      <label htmlFor="setup-code">One-time setup code</label><input id="setup-code" type="password" autoComplete="off" required maxLength={128} value={bootstrap} onChange={e=>setBootstrap(e.target.value)}/>
      <label htmlFor="setup-user">Owner username</label><input id="setup-user" autoComplete="username" required minLength={3} maxLength={32} value={username} onChange={e=>setUsername(e.target.value)}/>
      <label htmlFor="setup-password">Owner password (14+ characters)</label><input id="setup-password" type="password" autoComplete="new-password" required minLength={14} value={password} onChange={e=>setPassword(e.target.value)}/>
      <label htmlFor="setup-repeat">Confirm password</label><input id="setup-repeat" type="password" autoComplete="new-password" required minLength={14} value={repeat} onChange={e=>setRepeat(e.target.value)}/>
      <ErrorMessage message={error}/><button className="btn btn-primary" type="submit" disabled={working}>{working?'Creating owner…':'Create owner'}</button>
      <button type="button" className="text-action" disabled={working} onClick={()=>{setBootstrap('');setPassword('');setRepeat('');setError(null);setStep(1);}}>Back</button>
      </form></>
    :<><h2>Owner created</h2><p>Your secure management account is ready. Continue to server configuration in Glass. No storage or remote desktop has been enabled.</p><RemoteDesktopGuide/><p className="small-muted">You can review storage and network observations in Glass next; disks and SMB still require separate explicit approval.</p>
      <button className="btn btn-primary" onClick={onComplete}>Finish setup · Open Glass <Icon name="arrow"/></button></>}
  </div></main>;
}
function Loading() { return <main className="auth-screen"><div className="loading"><span className="brand-mark"><Icon name="sparkles" size={28}/></span><h1>Connecting to Nexus…</h1><p>Checking the local HTTPS service</p></div></main>; }
function Offline({ message }: { message: string }) { return <main className="auth-screen"><div className="setup-card tile"><div className="big-icon"><Icon name="alert" size={32}/></div><h1>Console unavailable.</h1><p>{message}</p><p className="small-muted">Check that <code>nexus-auth</code> is running locally and that the browser trusts this server's HTTPS certificate.</p><button className="btn btn-primary" onClick={()=>window.location.reload()}><Icon name="refresh"/> Retry connection</button></div></main>; }

function UrBackupDiscoveryPanel({owner,csrf}:{owner:boolean;csrf:string}) {
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [loadingClients,setLoadingClients]=useState(false);
  const [scanning,setScanning]=useState(false);
  const scanRef=useRef<{user:string;pass:string;expires:number}|null>(null);
  const [scanEnded,setScanEnded]=useState(false);
  const [clientStatus,setClientStatus]=useState<UrBackupClientsReply|null>(null);
  const [selectedClientId,setSelectedClientId]=useState('');
  const [clientPlatform,setClientPlatform]=useState<'windows'|'linux'>('windows');
  const [clientError,setClientError]=useState<string|null>(null);
  const [report,setReport]=useState<UrBackupStatus|null>(null);
  const [error,setError]=useState(false);
  useEffect(()=>{
    let live=true;
    void api.urbackupStatus().then(observation=>{
      if(!live)return;
      const valid=observation?.api_version==='v1' &&
        observation.source==='local_dpkg_systemd_read_only' &&
        observation.scope==='nexus_host_only' && observation.data_simulated===false &&
        observation.backup_engine_integrated===false &&
        observation.backup_repository_verified===false &&
        observation.client_backups_verified===false &&
        observation.restore_verified===false && observation.privileged_actions===false &&
        observation.local_web_port?.host==='127.0.0.1' &&
        observation.local_web_port.port===55414 &&
        observation.local_web_port.service_identity_verified===false &&
        observation.local_web_port.client_status_read===false &&
        observation.local_web_port.transport==='tcp_connect_only' &&
        ['not_checked','not_reachable','reachable_unverified'].includes(observation.local_web_port.status);
      setReport(valid?observation:null);setError(!valid);
    }).catch(()=>{if(live){setReport(null);setError(true);}});
    return()=>{live=false;};
  },[]);
  useEffect(()=>{
    // UrBackup's own LAN discovery is server-driven. During this explicit,
    // one-minute owner session, poll only its authenticated *observed list*.
    // There is no active LAN port scan, client trust change or credentials
    // persisted to disk.
    if(!scanning)return;
    let live=true;
    let busy=false;
    const timer=window.setInterval(()=>{
      const lease=scanRef.current;
      if(!lease||Date.now()>lease.expires){
        scanRef.current=null;
        setScanning(false);setScanEnded(true);
        return;
      }
      if(busy)return;
      busy=true;
      void api.urbackupClients(csrf,lease.user,lease.pass).then(observed=>{
        if(!live)return;
        if(observed?.api_version!=='v1'||
           observed.source!=='urbackup_authenticated_status_api'||
           observed.scope!=='local_urbackup_status_only'||
           observed.authenticated!==true||observed.data_simulated!==false||
           observed.credentials_stored!==false||observed.privileged_actions!==false||
           !Array.isArray(observed.clients)||
           buildBackupFleetOverview(observed,Math.floor(Date.now()/1000)).state==='unavailable'){
          throw new Error('Invalid LAN discovery readback');
        }
        setClientStatus(observed);
      }).catch(()=>{
        if(live){
          scanRef.current=null;setScanning(false);setScanEnded(true);
          setClientError('Automatic discovery stopped: UrBackup status became unavailable. Nothing was enrolled.');
        }
      }).finally(()=>{busy=false;});
    },12000);
    const stop=window.setTimeout(()=>{
      scanRef.current=null;setScanning(false);setScanEnded(true);
    },66000);
    return ()=>{live=false;window.clearInterval(timer);window.clearTimeout(stop);};
  },[scanning,csrf]);
  useEffect(()=>()=>{scanRef.current=null;},[]);
  async function loadClients(e:FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if(!owner||loadingClients)return;
    const submitter=(e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement|null;
    const autoScan=submitter?.value==='find-lan';
    const oneTimePassword=password;
    scanRef.current=null;setScanning(false);setScanEnded(false);
    setPassword('');setClientStatus(null);setSelectedClientId('');setClientError(null);setLoadingClients(true);
    try{
      const observed=await api.urbackupClients(csrf,username,oneTimePassword);
      if(observed?.api_version!=='v1'||observed.source!=='urbackup_authenticated_status_api'||
         observed.scope!=='local_urbackup_status_only'||observed.data_simulated!==false||
         observed.authenticated!==true||observed.credentials_stored!==false||
         observed.client_ips_included!==false||observed.privileged_actions!==false||
         observed.restore_verified!==false||!Array.isArray(observed.clients)||
         observed.client_count!==observed.clients.length||observed.clients.length>128||
         observed.clients.some(row=>!Number.isSafeInteger(row.id)||row.id<=0||typeof row.name!=='string'||
           !['reported_ok','reported_not_ok','unknown'].includes(row.file_status)||
           !['reported_ok','reported_not_ok','unknown'].includes(row.image_status))){
        throw new Error('Unexpected UrBackup response');
      }
      // The detailed backup-start workflow must not receive a snapshot
      // that failed the same strict schema used for the fleet overview.
      if(buildBackupFleetOverview(observed, Math.floor(Date.now()/1000)).state==='unavailable'){
        throw new Error('Invalid UrBackup client snapshot');
      }
      setClientStatus(observed);
      if(autoScan){
        scanRef.current={user:username,pass:oneTimePassword,expires:Date.now()+65000};
        setScanning(true);
      }
    }catch(exc){
      setClientError(exc instanceof ApiError&&exc.code==='urbackup_login_denied'?
        'UrBackup rejected these credentials or status permissions.':
        'Client status unavailable. Check local UrBackup service and status-only account access.');
    }finally{setLoadingClients(false);}
  }
  const packageLabel=report?.package_status==='installed'?'Installed (observed)':
    report?.package_status==='not_installed'?'Not installed':'Unavailable';
  const serviceLabel=report?.service_status==='active'?'Running (observed)':
    report?.service_status==='inactive'?'Inactive':
    report?.service_status==='not_found'?'Not found':
    report?.service_status==='failed'?'Failed':'Unavailable or not verified';
  return <Tile><div className="tile-title"><span><Icon name="backup"/> UrBackup server detection</span><span className="tag">B012 · Read-only</span></div>
    <p className="small-muted">Local Debian package and systemd observations only. No backups or restores have been independently verified.</p>
    {error?<ErrorMessage message="UrBackup status unavailable; no installed or running service is inferred."/>:
      !report?<p>Checking local UrBackup service…</p>:
      <div className="settings-grid">
        <div><small>Server package</small><strong>{packageLabel}</strong></div>
        <div><small>Service</small><strong>{serviceLabel}</strong></div>
        <div><small>Unit</small><strong>{report.service_unit||'Not verified'}</strong></div>
        <div><small>Local web port 55414</small><strong>{report.local_web_port?.status==='reachable_unverified'?'Reachable (identity unverified)':report.local_web_port?.status==='not_reachable'?'Not reachable':'Not checked'}</strong></div>
      </div>}
    <p className="small-muted">Port 55414 is probed only on the Nexus server itself. Another process could own that port, and this check does not identify UrBackup or read client data.</p>
    <p className="small-muted">Even if a service is running, it does not establish a usable backup repository, client backups, access control or restore capability. Nexus does not automatically start backup jobs or verify completed restores.</p>
    {owner?<div className="backup-review">
      <section aria-label="Add computer to Nexus" className="content-stack">
        <h3>Add computer</h3>
        <p className="small-muted">Install the official UrBackup client on the computer you want to protect. On the same subnet it is discovered automatically; the Linux client does not need an authentication key. The optional Nexus Linux Client helps you approve a local folder.</p>
        <p className="small-muted">The one-time status account below is separate from the client authentication key and is held in memory for the request only. <strong>Find computers automatically</strong> checks UrBackup for about 65 seconds; it does not scan arbitrary IP addresses or approve a server automatically.</p>
      </section>
      <h3>Find computers on this network</h3>
      <form className="field-form narrow-form" onSubmit={e=>void loadClients(e)}>
        <label htmlFor="urbackup-username">UrBackup status account</label>
        <input id="urbackup-username" autoComplete="off" required maxLength={64} value={username} onChange={e=>setUsername(e.target.value)}/>
        <label htmlFor="urbackup-password">UrBackup password (one-time)</label>
        <input id="urbackup-password" type="password" autoComplete="off" required value={password} onChange={e=>setPassword(e.target.value)}/>
        <button type="submit" value="read" className="btn btn-secondary" disabled={loadingClients||scanning||!password}>{loadingClients?'Reading status…':'Read backup client status'}</button>
        <button type="submit" value="find-lan" className="btn btn-primary" disabled={loadingClients||scanning||!password}>{loadingClients?'Finding computers…':'Find computers automatically'}</button>
      </form>
      {scanning&&<div role="status" className="content-stack">
        <p>Discovering on the LAN… Nexus is checking UrBackup's observed client list. Discovered computers appear below. No computer is enrolled without your selection.</p>
        <button type="button" className="btn btn-secondary" onClick={()=>{
          scanRef.current=null;setScanning(false);setScanEnded(true);
        }}>Stop discovery</button>
      </div>}
      {scanEnded&&!scanning&&<p role="status">LAN discovery check finished. If your computer is missing, use the network guidance below; no connection was inferred.</p>}
      <details><summary>Computer not found? Different VLAN, Wi-Fi or remote network</summary>
        <p className="small-muted">The native UrBackup LAN method needs UDP discovery reaching the client. For a different subnet, use the UrBackup server's <strong>Discover new client via IP/hostname hint</strong> option in its authenticated Status screen. This is not a blind network scan.</p>
        <p className="small-muted">Across NAT/the Internet, create an Internet client on the UrBackup server, then use <strong>Connect this computer</strong> in Nexus Linux Client with its server-generated name and key. The default Internet client TCP port is <code>55415</code> (web administration is <code>55414</code>). Never trust an unknown server automatically.</p>
        <p className="small-muted">Allow the applicable trusted-network traffic: UrBackup's discovery on UDP 35622, and client file/command traffic on TCP 35621 and 35623; route and firewall rules depend on the chosen mode.</p>
      </details>
      <LinuxClientEnrollment csrf={csrf} serverActive={report?.service_status==='active'}/>
      {clientError&&<ErrorMessage message={clientError}/>}
      <BackupFleetOverview report={clientStatus}
        selectedClientId={selectedClientId} onSelectClient={setSelectedClientId}/>
      <div className="row" role="group" aria-label="Backup client operating system">
        <button type="button" className="btn btn-secondary"
          aria-pressed={clientPlatform==='windows'}
          onClick={()=>{setClientPlatform('windows');setSelectedClientId('');}}>
          Windows backups
        </button>
        <button type="button" className="btn btn-secondary"
          aria-pressed={clientPlatform==='linux'}
          onClick={()=>{setClientPlatform('linux');setSelectedClientId('');}}>
          Linux backups
        </button>
      </div>
      <details className="backup-review">
        <summary>Advanced: schedules, exclusions and retention</summary>
        <p className="small-muted">The simple path is: connect one computer, add a test folder and confirm a first file backup. Set a recurring schedule or adjust exclusions and retention here afterward.</p>
        <BackupPolicyWizard key={`backup-policy-${clientPlatform}`}
          client={clientStatus?.clients.find(c=>String(c.id)===selectedClientId)??null}
          platform={clientPlatform} server={report} csrf={csrf}
          observedEpoch={clientStatus?.observed_epoch??null}/>
        <BackupManagementPanel key={`backup-management-${clientPlatform}`}
          client={clientStatus?.clients.find(c=>String(c.id)===selectedClientId)??null}
          platform={clientPlatform} server={report} csrf={csrf}
          observedEpoch={clientStatus?.observed_epoch??null}/>
      </details>
      <WindowsFirstBackup key={`first-backup-${clientPlatform}`} platform={clientPlatform}
        clients={clientStatus} server={report} csrf={csrf}
        selectedClientId={selectedClientId} onSelectClient={setSelectedClientId}/>
    </div>:<p className="small-muted">Only a Nexus owner can request a one-time authenticated UrBackup client list.</p>}
  </Tile>;
}

function ModulePage({ id, cap, owner, csrf }: { id: string; cap?: Capability; owner:boolean; csrf:string }) {
  const content = MODULE_COPY[id];
  if (!content) return null;
  return <div className="content-stack"><Tile className="module-hero"><div className="module-hero-top"><span className="eyebrow">MODULE · {content.milestone}</span><Status cap={cap}/></div><h2>{content.title}</h2><p>{content.summary}</p><div className="notice"><Icon name="alert" size={20}/><div><strong>{id==='backup'?'UrBackup status and owner-confirmed backup requests are available.':'Live integration is not available in this build.'}</strong><br/>This screen never substitutes demo figures for actual host or backup status. {id==='backup'?'Status requires a one-time owner login; completion and restore verification remain separate acceptance steps.':cap?.state === 'detected_unverified' ? 'The Recovery service responds, but no restore has been validated.' : 'The provider has not been integrated.'}</div></div></Tile>
    {id==='backup'&&<Tile className="backup-review"><div className="content-stack">
      <h3>Add a computer to Nexus</h3>
      <p className="small-muted">Start here: detect an installed UrBackup client on your trusted LAN, select the observed computer, then configure its folders and schedule. Remote clients use approved pairing instead.</p>
      <button type="button" className="btn btn-primary" onClick={()=>{
        document.querySelector('[aria-label="Add computer to Nexus"]')?.scrollIntoView?.({behavior:'smooth',block:'start'});
      }}>Add computer <Icon name="arrow"/></button>
    </div></Tile>}
    {id==='backup'&&<UrBackupDiscoveryPanel owner={owner} csrf={csrf}/>} 
    <Tile><div className="tile-title"><span><Icon name="sparkles"/> Planned capabilities</span><span className="tag">Roadmap {content.milestone}</span></div><div className="feature-list">{content.details.map(x=><div key={x}><span className="empty-circle"/>{x}<span className="feature-qualifier">Planned</span></div>)}</div></Tile></div>;
}
type ApplicationAction = Extract<SetupAction, `docker-${string}` | `music-${string}`>;
const APPLICATION_ACTIONS: Record<ApplicationAction,{label:string;confirmation:string;description:string}> = {
  'docker-install': {label:'Install and enable Docker',confirmation:'INSTALL AND ENABLE DOCKER ENGINE',description:'Install Debian 13 Docker packages, enable the Engine at startup and start it now. Docker may add its own firewall rules.'},
  'docker-engine-start': {label:'Start Docker Engine',confirmation:'START DOCKER ENGINE',description:'Start the installed Docker Engine service.'},
  'docker-sample-up': {label:'Create or start sample',confirmation:'CREATE OR START NEXUS SAMPLE',description:'Create the fixed sample web service or start it again. Its site files stay on the server.'},
  'docker-sample-update': {label:'Update sample image',confirmation:'UPDATE NEXUS SAMPLE IMAGE',description:'Pull the current nginx stable image and recreate the sample. The persistent site directory is retained.'},
  'docker-sample-restart': {label:'Restart sample',confirmation:'RESTART NEXUS SAMPLE',description:'Restart only the Nexus sample container.'},
  'docker-sample-stop': {label:'Stop sample',confirmation:'STOP NEXUS SAMPLE',description:'Stop only the Nexus sample container. Its files remain on disk.'},
  'docker-sample-remove': {label:'Remove sample container',confirmation:'REMOVE NEXUS SAMPLE CONTAINER',description:'Remove only the sample container. The persistent site files and Compose network are kept for a later start.'},
  'music-install': {label:'Install OwnTone',confirmation:'INSTALL OWNTONE MUSIC SERVER',description:'Fetch the pinned OwnTone Debian 13 package from the OwnTone project, verify its SHA-256, and install required dependencies without removing or upgrading packages. The service remains stopped until you enable it.'},
  'music-enable': {label:'Enable and start OwnTone',confirmation:'ENABLE OWNTONE MUSIC SERVER',description:'Start OwnTone using its current listener. It stays on loopback unless the separate DAAP sharing setting has been enabled for a selected private LAN address.'},
  'music-disable': {label:'Stop and disable OwnTone',confirmation:'STOP AND DISABLE OWNTONE',description:'Stop OwnTone and prevent it from starting at boot. Its package and service data remain installed.'},
  'music-restart': {label:'Restart OwnTone',confirmation:'RESTART OWNTONE MUSIC SERVER',description:'Restart the managed loopback-only OwnTone service and confirm its local API responds.'},
  'music-library-set': {label:'Use this folder and scan',confirmation:'USE THIS FOLDER AS OWNTONE MUSIC LIBRARY',description:'Use the exact mounted server folder shown below. Nexus checks the mount and read access, exposes it read-only inside OwnTone, and starts a scan if the service is enabled.'},
  'music-rescan': {label:'Rescan music folder',confirmation:'RESCAN OWNTONE MUSIC LIBRARY',description:'Ask OwnTone to rescan the configured folder. The service reports whether a scan is in progress and the current indexed counts.'},
  'music-sharing-enable': {label:'Enable or update DAAP sharing',confirmation:'ENABLE DAAP AND BONJOUR SHARING',description:'Bind OwnTone to the selected private server address and advertise the DAAP library using Bonjour. Nexus creates separate strong DAAP and web-admin passwords. TCP 3689 and UDP 5353 may need to be allowed on your trusted LAN; Nexus does not change firewall rules.'},
  'music-sharing-disable': {label:'Disable LAN sharing',confirmation:'DISABLE DAAP AND BONJOUR SHARING',description:'Stop DAAP/Bonjour advertising and return OwnTone to loopback-only service. The library stays configured.'}
};
function appByteText(value:number|null|undefined):string {
  if(typeof value!=='number'||!Number.isFinite(value)||value<0)return 'Unavailable';
  if(value<1024)return `${Math.round(value)} B`;
  const units=['KiB','MiB','GiB','TiB'];let amount=value/1024,index=0;
  while(amount>=1024&&index<units.length-1){amount/=1024;index++;}
  return `${amount.toFixed(amount<10?1:0)} ${units[index]}`;
}
function ApplicationsPage({owner,csrf,onNavigate}:{owner:boolean;csrf:string;onNavigate:(page:Page)=>void}) {
  const [report,setReport]=useState<SetupStatus|null>(null);
  const [urbackup,setUrbackup]=useState<UrBackupStatus|null>(null);
  const [virtualisation,setVirtualisation]=useState<VirtualisationStatus|null>(null);
  const [build,setBuild]=useState<InstalledBuild|null>(null);
  const [statusChecked,setStatusChecked]=useState<Date|null>(null);
  const [error,setError]=useState<string|null>(null);
  const [refreshing,setRefreshing]=useState(false);
  const [action,setAction]=useState<ApplicationAction|null>(null);
  const [musicPath,setMusicPath]=useState('');
  const [musicShareAddress,setMusicShareAddress]=useState('');
  const [musicShareName,setMusicShareName]=useState('Nexus Music');
  const [showDaapPassword,setShowDaapPassword]=useState(false);
  const [saving,setSaving]=useState(false);
  const [job,setJob]=useState<SetupJob|null>(null);
  const [notice,setNotice]=useState<string|null>(null);
  const load=useCallback(async()=>{
    if(!owner)return;
    setRefreshing(true);
    const [setupResult,backupResult,buildResult]=await Promise.allSettled([
      api.setupStatus(),api.urbackupStatus(),api.buildInfo()
    ]);
    if(setupResult.status==='fulfilled'&&setupResult.value?.ok===true){
      const next=setupResult.value;setReport(next);setJob(next.progress?.job??null);setError(null);
      const observed=next.virtualisation;
      setVirtualisation(observed?.source==='local_dpkg_systemd_read_only'&&
        observed.scope==='qemu_libvirt_host_only'&&observed.data_simulated===false?observed:null);
    }else{
      const reason=setupResult.status==='rejected'?setupResult.reason:null;
      setReport(null);setVirtualisation(null);setError(reason instanceof ApiError?
        `Component status unavailable (${reason.code}).`:'Component status unavailable.');
    }
    if(backupResult.status==='fulfilled'&&backupResult.value?.source==='local_dpkg_systemd_read_only'&&
       backupResult.value.scope==='nexus_host_only'&&backupResult.value.data_simulated===false){
      setUrbackup(backupResult.value);
    }else setUrbackup(null);
    if(buildResult.status==='fulfilled'&&buildResult.value?.source==='dpkg_database')setBuild(buildResult.value);
    else setBuild(null);
    setStatusChecked(new Date());
    if([setupResult,backupResult,buildResult].some(item=>item.status==='rejected'&&item.reason instanceof ApiError&&item.reason.status===401)){
      setUrbackup(null);setBuild(null);
    }
    setRefreshing(false);
  },[owner]);
  useEffect(()=>{void load();},[load]);
  useEffect(()=>{
    if(job?.state!=='running')return;
    const jobAction=job.action;
    const timer=window.setInterval(()=>{
      void api.setupStatus().then(next=>{
        setReport(next);
        if(next.progress?.job?.action===jobAction)setJob(next.progress.job);
      }).catch(()=>setError('The action is still running, but its status could not be refreshed.'));
    },1800);
    return()=>window.clearInterval(timer);
  },[job?.action,job?.state]);
  const app=report?.applications;
  const engine=app?.engine;
  const sample=app?.sample;
  const music=app?.music;
  const nexusState=build?.status==='installed'?
    (report?.health?.core?.ready===true?'Running':'Installed'):'Status unavailable';
  const nexusTone:ComponentTone=nexusState==='Running'?'good':nexusState==='Installed'?'attention':'unknown';
  const urbackupState: string = !urbackup?'Status unavailable':urbackup.package_status==='not_installed'?'Not installed':
    urbackup.package_status!=='installed'?'Status unavailable':urbackup.service_status==='active'?'Running':
    urbackup.service_status==='failed'?'Failed':`Installed · ${urbackup.service_status.replaceAll('_',' ')}`;
  const urbackupTone:ComponentTone=urbackupState==='Running'?'good':urbackupState==='Failed'?'bad':
    urbackupState==='Status unavailable'?'unknown':'attention';
  const dockerState: string = app?.available!==true?'Status unavailable':!engine?.installed?
    (app.install_available?'Not installed · install available':'Not installed'):
    engine.service.active==='active'?'Running':engine.service.active==='failed'?'Failed':
    `Installed · ${engine.service.active.replaceAll('_',' ')}`;
  const dockerTone:ComponentTone=dockerState==='Running'?'good':dockerState==='Failed'?'bad':
    dockerState==='Status unavailable'?'unknown':app?.install_available?'attention':'planned';
  const musicState: string = music?.available!==true?'Status unavailable':!music.installed?
    (music.install_available?'Not installed · install available':'Not installed'):
    music.service.active==='active'?'Running':music.service.active==='failed'?'Failed':
    `Installed · ${music.service.active.replaceAll('_',' ')}`;
  const musicTone:ComponentTone=musicState==='Running'?'good':musicState==='Failed'?'bad':
    musicState==='Status unavailable'?'unknown':music?.install_available?'attention':'planned';
  const qemuState: string = !virtualisation?'Status unavailable':virtualisation.qemu.status==='installed'?
    `Installed · ${virtualisation.qemu.version??'version unavailable'}`:
    virtualisation.qemu.status==='partial'?'Partial install':virtualisation.qemu.status==='not_installed'?
    (virtualisation.install_supported?'Not installed · setup available':'Not installed · manual setup'):'Status unavailable';
  const qemuTone:ComponentTone=qemuState.startsWith('Installed')?'good':qemuState==='Status unavailable'?'unknown':
    virtualisation?.qemu.status==='not_installed'&&virtualisation.install_supported?'attention':'planned';
  const libvirtState: string = !virtualisation?'Status unavailable':
    virtualisation.libvirt.service_state==='active'?'Running':
    virtualisation.libvirt.status==='installed'?`Installed · ${virtualisation.libvirt.service_state.replaceAll('_',' ')}`:
    virtualisation.libvirt.status==='partial'?'Partial install':
    virtualisation.libvirt.status==='not_installed'?(virtualisation.install_supported?'Not installed · setup available':'Not installed · manual setup'):'Status unavailable';
  const libvirtTone:ComponentTone=libvirtState==='Running'?'good':libvirtState==='Status unavailable'?'unknown':
    libvirtState.startsWith('Installed')||virtualisation?.libvirt.status==='not_installed'&&virtualisation.install_supported?'attention':'planned';
  const smbState: string = app?.smb?.available!==true?'Status unavailable':app.smb.active===true?'Running':
    app.smb.active===false?'Installed · stopped':'Status unavailable';
  const smbTone:ComponentTone=smbState==='Running'?'good':smbState==='Installed · stopped'?'attention':'unknown';
  const jumpTo=(id:string)=>document.getElementById(id)?.scrollIntoView({behavior:'smooth',block:'start'});
  const engineReady=Boolean(app?.available&&engine?.service.active==='active'&&app.compose.available);
  const configNeedsReview=sample?.state==='review_required';
  const chooseAction=(next:ApplicationAction)=>{setAction(next);setNotice(null);};
  useEffect(()=>{
    if(music?.sharing.enabled&&music.sharing.address){setMusicShareAddress(music.sharing.address);if(music.sharing.name)setMusicShareName(music.sharing.name);}
    else if(!musicShareAddress&&music?.lan_addresses[0])setMusicShareAddress(music.lan_addresses[0].address);
  },[music?.sharing.enabled,music?.sharing.address,music?.sharing.name,music?.lan_addresses,musicShareAddress]);
  const actionInfo=action?APPLICATION_ACTIONS[action]:null;
  const submitAction=async()=>{
    if(!owner||!action||saving||job?.state==='running')return;
    setSaving(true);setError(null);setNotice(null);
    try{
      const args:Record<string,string|number>=action==='music-library-set'?{path:musicPath.trim()}:
        action==='music-sharing-enable'?{address:musicShareAddress,name:musicShareName.trim()}:{};
      const result=await api.setupAction(csrf,action,args,'',APPLICATION_ACTIONS[action].confirmation);
      setJob(result.job);setAction(null);
      setNotice('Action accepted. Nexus will show the observed status when it finishes.');
    }catch(e){setError(e instanceof ApiError?`Action could not be started (${e.code}).`:'Action could not be started.');}
    finally{setSaving(false);}
  };
  if(!owner)return <div className="content-stack"><Tile className="module-hero"><span className="eyebrow">SERVER COMPONENTS</span><h2>Applications</h2><p>Only the server owner can inspect or manage optional services.</p><div className="notice"><Icon name="lock"/><div>Component status and management require an owner account.</div></div></Tile></div>;
  const actionButtons:Array<{id:ApplicationAction;disabled?:boolean;danger?:boolean}> = [];
  const musicButtons:Array<{id:ApplicationAction;danger?:boolean}> = [];
  if(engine?.installed&&engine.service.load!=='not-found'&&engine.service.active!=='active')actionButtons.push({id:'docker-engine-start'});
  if(engineReady&&!configNeedsReview){
    actionButtons.push({id:'docker-sample-up',disabled:sample?.state==='running'});
    actionButtons.push({id:'docker-sample-update'});
    actionButtons.push({id:'docker-sample-restart',disabled:sample?.state!=='running'});
    actionButtons.push({id:'docker-sample-stop',disabled:sample?.state!=='running'});
    if(sample?.configured)actionButtons.push({id:'docker-sample-remove',danger:true});
  }
  if(music?.available&&music.install_available&&!music.installed)musicButtons.push({id:'music-install'});
  if(music?.available&&music.installed&&music.managed){
    if(!music.enabled)musicButtons.push({id:'music-enable'});
    if(music.enabled){
      musicButtons.push({id:'music-restart'});
      musicButtons.push({id:'music-disable',danger:true});
    }
    if(!music.enabled&&music.service.active==='active')musicButtons.push({id:'music-disable',danger:true});
  }
  return <div className="content-stack applications-page">
    <Tile className="module-hero"><div className="module-hero-top"><span className="eyebrow">APPLICATIONS · STATUS &amp; MANAGEMENT</span><button className="btn btn-light btn-small" type="button" onClick={()=>void load()} disabled={refreshing}><Icon name="refresh" size={14}/>{refreshing?'Checking…':'Refresh all status'}</button></div><h2>Applications</h2><p>Check what is installed and running, then open the relevant setup or management controls. Refresh reads the host package and service state; it does not change the server.</p>
      <small className="component-last-checked">{statusChecked?`Last checked ${timeLabel(statusChecked)}`:'Status has not been checked yet'}</small>
      {error&&<div className="error-note"><Icon name="alert"/><span>{error}</span></div>}
      {notice&&<div className="notice"><Icon name="check"/><div>{notice}</div></div>}
    </Tile>
    <Tile className="component-overview"><div className="tile-title"><span><Icon name="server"/> Installed component summary</span><span className="tag">Live observations</span></div>
      <div className="component-summary-grid">
        <ComponentSummaryCard name="Nexus Suite" state={nexusState} tone={nexusTone}
          detail={build?.version?`${build.package} ${build.version} · Core ${report?.health?.core?.ready===true?'ready':'not confirmed'}`:'Package version unavailable'} />
        <ComponentSummaryCard name="UrBackup" state={urbackupState} tone={urbackupTone}
          detail={urbackup?.service_unit??(urbackup?.package_status==='not_installed'?'Server package not installed':'Package/service check unavailable')}
          action="Open backup setup" onAction={()=>onNavigate('backups')} />
        <ComponentSummaryCard name="Docker Engine" state={dockerState} tone={dockerTone}
          detail={engine?.server_version??engine?.cli_version??(app?.install_available?'Install is available on this host':'Engine version unavailable')}
          action="Docker controls" onAction={()=>jumpTo('docker-component')} />
        <ComponentSummaryCard name="OwnTone" state={musicState} tone={musicTone}
          detail={music?.package_version??(music?.install_available?'Install is available on this host':'Package version unavailable')}
          action="OwnTone controls" onAction={()=>jumpTo('owntone-component')} />
        <ComponentSummaryCard name="QEMU" state={qemuState} tone={qemuTone}
          detail={virtualisation?.qemu.binary_present?'qemu-system-x86_64 detected':virtualisation?.install_supported?'Debian 13 install is available':'QEMU package check unavailable'}
          action="Virtual machine setup" onAction={()=>onNavigate('virtualisation')} />
        <ComponentSummaryCard name="libvirt / KVM" state={libvirtState} tone={libvirtTone}
          detail={virtualisation?`KVM device ${virtualisation.kvm_device.replaceAll('_',' ')}${virtualisation.libvirt.service_unit?` · ${virtualisation.libvirt.service_unit}`:''}`:'Libvirt/KVM check unavailable'}
          action="Virtual machine setup" onAction={()=>onNavigate('virtualisation')} />
        <ComponentSummaryCard name="SMB sharing" state={smbState} tone={smbTone}
          detail={app?.smb?.configured===true?'Share configured · client access not verified':'No configured share or status unavailable'}
          action="Shared folders" onAction={()=>onNavigate('shares')} />
      </div>
      <p className="small-muted component-summary-note">“Running” reflects the observed local service or Core readiness. QEMU is a per-guest process, so its binary is shown as installed; the libvirt service and KVM device are checked separately. This page reports installed versions and service state; use Components for system package updates. A package being present does not mean backups, guest access or restore have been verified.</p>
    </Tile>
    <Tile id="docker-component"><div className="tile-title"><span><Icon name="app"/> Docker &amp; Compose</span><span className="tag">B032</span></div><p className="small-muted">The optional Engine manages a constrained loopback sample. Nexus does not expose Docker socket access to the web process.</p>
      <div className="container-status-grid">
        <div className="container-status-card"><small>Docker Engine</small><strong>{engine?.service.load==='not-found'&&engine.cli_version?'CLI found · no Engine service':engine?.service.active==='active'?(engine.server_version?`Running · ${engine.server_version}`:'Running · version unavailable'):engine?.installed?`Installed · ${engine.service.active}`:'Not installed'}</strong><span>{engine?.cli_version??app?.distribution??'Status not loaded'}</span></div>
        <div className="container-status-card"><small>Docker Compose</small><strong>{app?.compose.available?'Available':'Unavailable'}</strong><span>{app?.compose.version??'Compose v2 required'}</span></div>
        <div className="container-status-card"><small>Nexus sample</small><strong>{sample?.state?sample.state.replaceAll('_',' '):'Not checked'}</strong><span>{sample?.health?`Health ${sample.health}`:sample?.configured?'Health not reported':'Not created'}</span></div>
      </div>
      {report&&app?.available===true&&<div className="container-metrics">
        <div><small>Sample CPU</small><strong>{typeof sample?.cpu_percent==='number'?`${sample.cpu_percent.toFixed(1)}%`:'Unavailable'}</strong></div>
        <div><small>Sample memory</small><strong>{sample?.memory_used_bytes!=null?`${appByteText(sample.memory_used_bytes)}${sample.memory_limit_bytes!=null?` / ${appByteText(sample.memory_limit_bytes)}`:''}`:'Unavailable'}</strong></div>
        <div><small>Persistent site data</small><strong>{appByteText(sample?.persistent_data_bytes)}</strong></div>
        <div><small>Published address</small><strong>{app?.published_address??'Unavailable'}</strong></div>
      </div>}
      {!app?.available&&<div className="notice"><Icon name="alert"/><div>Docker status adapter is unavailable. The console will not infer engine or container state.</div></div>}
      {app?.available&&!engine?.installed&&<div className="notice"><Icon name="alert"/><div>{app.install_available?'Docker is optional. Installing it downloads Debian packages, enables the Engine at startup and may add Docker firewall rules.':app.supported_for_install?'An existing Docker client, service or socket was detected. Automatic installation is paused to avoid replacing it.':'Automatic installation is limited to Debian 13; existing Docker engines are detected without replacement.'}</div></div>}
      {app?.available&&engine?.installed&&engine.service.load==='not-found'&&<div className="notice"><Icon name="alert"/><div>A Docker client was detected without a systemd Engine service. Nexus will not replace or start this installation; review it on the server.</div></div>}
      {app&&engine?.installed&&engine.service.active==='active'&&!app.compose.available&&<div className="notice"><Icon name="alert"/><div>A Docker Engine is present, but Docker Compose v2 was not detected. Nexus will not replace the existing Engine.</div></div>}
      {configNeedsReview&&<div className="error-note"><Icon name="alert"/><span>The saved sample configuration or container identity differs from Nexus’s fixed template. Management is paused for review.</span></div>}
    </Tile>
    {app?.available&&app.install_available&&!engine?.installed&&<Tile><div className="tile-title"><span><Icon name="app"/> Optional runtime</span><span className="tag">Owner action</span></div><p className="small-muted">Nexus installs only the Debian 13 <code>docker.io</code> and Compose packages, without removing packages or adding an account to the Docker group.</p><button type="button" className="btn btn-primary" disabled={Boolean(job?.state==='running')} onClick={()=>chooseAction('docker-install')}>Install and enable Docker</button></Tile>}
    {actionButtons.length>0&&<Tile><div className="tile-title"><span><Icon name="app"/> Sample service controls</span><span className="tag">Owner only</span></div><p className="small-muted">The sample has a read-only container filesystem, CPU and memory limits, and a loopback-only port. Its persistent files stay at <code>{app?.persistent_data_path??'the Nexus sample data directory'}</code>, including after container removal.</p><div className="container-action-list">{actionButtons.map(({id,disabled,danger})=><button key={id} type="button" className={`btn ${danger?'btn-danger':'btn-light'}`} disabled={disabled||Boolean(job?.state==='running')} onClick={()=>chooseAction(id)}>{APPLICATION_ACTIONS[id].label}</button>)}</div></Tile>}
    <Tile id="owntone-component" className="music-server-card"><div className="tile-title"><span><Icon name="app"/> OwnTone music server</span><span className="tag">B033 · Music Server</span></div>
      <div className="container-status-grid">
        <div className="container-status-card"><small>Service</small><strong>{music?.state?music.state.replaceAll('_',' '):'Not checked'}</strong><span>{music?.managed?(music.enabled?'Enabled by Nexus':'Disabled by Nexus'):music?.service.enabled&&music.service.enabled!=='disabled'?`Systemd ${music.service.enabled}`:'Not managed'}</span></div>
        <div className="container-status-card"><small>OwnTone package</small><strong>{music?.package_version??(music?.installed?'Version unavailable':'Not installed')}</strong><span>{music?.architecture??music?.distribution??'Status not loaded'}</span></div>
        <div className="container-status-card"><small>Local API</small><strong>{music?.api.state==='available'?'Responding':music?.service.active==='active'?'Unavailable':'Not running'}</strong><span>{music?.api.version?`OwnTone ${music.api.version}`:'No response observed'}</span></div>
      </div>
      {music?.available===false&&<div className="notice"><Icon name="alert"/><div>OwnTone status adapter is unavailable. Nexus will not infer package or service state.</div></div>}
      {music?.available&&music.install_available&&<div className="notice"><Icon name="alert"/><div>Optional upstream package for Debian 13 amd64/arm64. Installing may also install the required Avahi service. Nexus checks the pinned package hash and prevents APT removals, upgrades and extra recommended packages. OwnTone stays stopped until you enable it.</div></div>}
      {music?.available&&music.installed&&!music.managed&&<div className="error-note"><Icon name="alert"/><span>An OwnTone package, configuration or service override already exists and is not managed by Nexus. No automatic changes are available.</span></div>}
      {music?.available&&music.supported_for_install&&!music.installed&&!music.install_available&&<div className="error-note"><Icon name="alert"/><span>Nexus could not verify a clean OwnTone install target. An existing package, service, configuration, account or data path may need manual review.</span></div>}
      {music?.available&&music.managed&&<div className="music-server-details"><span>Configured listener <strong>{music.configured_listener}</strong></span><span>Configured announcements <strong>{music.service_announcements?`${music.service_announcements.daap?'DAAP enabled':'DAAP off'} · web/RSP off`:'Unknown'}</strong></span><span>Music folder <strong>{music.library_configured?music.library.state.replaceAll('_',' '):'Not configured'}</strong></span></div>}
      {!music?.supported_for_install&&!music?.installed&&music?.available&&<p className="small-muted">Automatic OwnTone installation is limited to Debian 13 on amd64 or arm64.</p>}
      {musicButtons.length>0&&<div className="container-action-list music-actions">{musicButtons.map(({id,danger})=><button key={id} type="button" className={`btn ${danger?'btn-danger':'btn-light'}`} disabled={Boolean(job?.state==='running')} onClick={()=>chooseAction(id)}>{APPLICATION_ACTIONS[id].label}</button>)}</div>}
      {music?.installed&&music.managed&&<div className="music-library-setup">
        <div className="tile-title"><span><Icon name="storage"/> Music library</span><span className="tag">Alpha3-57</span></div>
        <p className="small-muted">Choose a folder on a mounted server disk or SMB share. Supported mounts include ext4, XFS, Btrfs, ZFS, mergerfs, SMB/CIFS and NFS under <code>/srv</code>, <code>/mnt</code> or <code>/media</code>. The <code>owntone</code> account must already have read access; Nexus never changes folder permissions.</p>
        <label htmlFor="music-library-path">Folder path on the Nexus server</label>
        <input id="music-library-path" autoComplete="off" spellCheck={false} value={musicPath} onChange={event=>setMusicPath(event.target.value)} placeholder="/srv/nexus-pool/Music" />
        <div className="music-library-status">
          <div><small>Index status</small><strong>{music.library.state.replaceAll('_',' ')}</strong></div>
          <div><small>Tracks</small><strong>{music.library.tracks??'—'}</strong></div>
          <div><small>Artists</small><strong>{music.library.artists??'—'}</strong></div>
          <div><small>Albums</small><strong>{music.library.albums??'—'}</strong></div>
        </div>
        {music.library_configured&&<p className="small-muted">Current folder: <code>{music.library.path}</code>{music.library.filesystem?` · ${music.library.filesystem}`:''}{music.library.updated_at?` · updated ${music.library.updated_at}`:''}</p>}
        <div className="container-action-list music-actions">
          <button type="button" className="btn btn-primary" disabled={!musicPath.trim()||Boolean(job?.state==='running')} onClick={()=>chooseAction('music-library-set')}>Use folder and scan</button>
          {music.library_configured&&music.enabled&&music.service.active==='active'&&<button type="button" className="btn btn-light" disabled={Boolean(job?.state==='running')} onClick={()=>chooseAction('music-rescan')}>Rescan folder</button>}
          <button type="button" className="btn btn-light btn-small" disabled={refreshing} onClick={()=>void load()}><Icon name="refresh" size={14}/>{refreshing?'Checking…':'Refresh index status'}</button>
        </div>
        <div className="notice"><Icon name="lock"/><div>The selected folder is bind-mounted read-only inside OwnTone. Library counts and scan state come from its API; Nexus does not expose playback controls in this build.</div></div>
      </div>}
      {music?.installed&&music.managed&&<div className="music-library-setup">
        <div className="tile-title"><span><Icon name="network"/> DAAP &amp; Bonjour sharing</span><span className="tag">Alpha3-58 · opt in</span></div>
        <div className="container-status-grid">
          <div className="container-status-card"><small>LAN sharing</small><strong>{music.sharing.enabled?music.sharing.state.replaceAll('_',' '):'Disabled'}</strong><span>{music.sharing.enabled&&music.sharing.address?`${music.sharing.address}:3689 · ${music.sharing.interface??'interface unavailable'}`:'Loopback-only listener'}</span></div>
          <div className="container-status-card"><small>Bonjour</small><strong>{music.sharing.discovery==='configured_unverified'?'Configured · unverified':music.sharing.discovery==='not_configured'?'Not configured':'Unavailable'}</strong><span>Avahi service {music.sharing.avahi}</span></div>
          <div className="container-status-card"><small>Library name</small><strong>{music.sharing.name??'Not shared'}</strong><span>DAAP port 3689/TCP</span></div>
        </div>
        {!music.sharing.enabled&&<>
          <label htmlFor="music-share-address">Server address on your trusted LAN</label>
          <select id="music-share-address" value={musicShareAddress} onChange={event=>setMusicShareAddress(event.target.value)}>
            <option value="">Choose a server address</option>
            {music.lan_addresses.map(item=><option key={`${item.interface}-${item.address}`} value={item.address}>{item.address} · {item.interface}/{item.prefix_length}</option>)}
          </select>
          <label htmlFor="music-share-name">Name shown in music clients</label>
          <input id="music-share-name" autoComplete="off" maxLength={48} value={musicShareName} onChange={event=>setMusicShareName(event.target.value)} placeholder="Nexus Music" />
          {music.lan_addresses.length===0&&<div className="notice"><Icon name="alert"/><div>No private IPv4 address is currently available. Connect the server to a private LAN and refresh status.</div></div>}
          {music.sharing.avahi!=='active'&&<div className="notice"><Icon name="alert"/><div>Avahi is not running. Bonjour discovery requires the Avahi daemon to be active.</div></div>}
          {!music.library_configured&&<p className="small-muted">Choose and index a music folder first. LAN sharing becomes available after OwnTone is running.</p>}
          <button type="button" className="btn btn-primary" disabled={!music.library_configured||!music.enabled||music.service.active!=='active'||music.api.state!=='available'||music.sharing.avahi!=='active'||!musicShareAddress||!musicShareName.trim()||Boolean(job?.state==='running')} onClick={()=>chooseAction('music-sharing-enable')}>Enable DAAP sharing</button>
        </>}
        {music.sharing.enabled&&<>
          <label htmlFor="music-daap-password">Password for DAAP music clients</label>
          <input id="music-daap-password" type={showDaapPassword?'text':'password'} readOnly value={music.sharing.daap_password??''} autoComplete="off" />
          <div className="container-action-list music-actions">
            <button type="button" className="btn btn-light" onClick={()=>setShowDaapPassword(value=>!value)}>{showDaapPassword?'Hide password':'Show password'}</button>
            <button type="button" className="btn btn-light" disabled={!music.sharing.daap_password} onClick={()=>{if(music.sharing.daap_password)void navigator.clipboard.writeText(music.sharing.daap_password).then(()=>setNotice('DAAP password copied to clipboard.')).catch(()=>setError('Could not access the clipboard.'));}}>Copy password</button>
            <button type="button" className="btn btn-light" disabled={Boolean(job?.state==='running')} onClick={()=>chooseAction('music-sharing-disable')}>Disable LAN sharing</button>
          </div>
        </>}
        <div className="notice"><Icon name="lock"/><div>DAAP sharing is password protected and bound to one private IPv4 address. OwnTone serves its web interface and API on the same TCP port; a separate generated admin password protects those routes and is not shown here. Network traffic is unencrypted, so use only a trusted LAN. Nexus does not open firewall ports or configure the router. Bonjour discovery normally stays on its subnet; across VLANs, allow TCP 3689 and UDP 5353 or connect by the server address. Never forward this service to the public internet.</div></div>
      </div>}
      <p className="small-muted">OwnTone shares only locally owned, non-DRM files. Spotify downloads and DRM removal are not supported.</p>
      {music?.package_source&&<a className="text-action music-source-link" href={music.package_source} target="_blank" rel="noreferrer">OwnTone package source</a>}
    </Tile>
    {action&&actionInfo&&<Tile className="container-confirm"><div className="tile-title"><span><Icon name="shield"/> Confirm {actionInfo.label}</span><button type="button" className="text-action" onClick={()=>setAction(null)}>Cancel</button></div><p className="small-muted">{actionInfo.description}</p>{action==='music-library-set'&&<p>Selected folder: <code>{musicPath.trim()||'No folder entered'}</code></p>}{action==='music-sharing-enable'&&<p>Selected address: <code>{musicShareAddress||'No address selected'}</code> · Library name: <code>{musicShareName.trim()||'No name entered'}</code></p>}<div className="field-form"><p className="small-muted">Authorised by your current owner session.</p><button type="button" className="btn btn-primary" disabled={saving||job?.state==='running'||(action==='music-library-set'&&!musicPath.trim())||(action==='music-sharing-enable'&&(!musicShareAddress||!musicShareName.trim()))} onClick={()=>void submitAction()}>{saving?'Submitting…':actionInfo.label}</button></div></Tile>}
    {job&&<Tile className="setup-job"><div className="tile-title"><span><Icon name={job.state==='failed'?'alert':'clock'}/> Latest action</span><span className="tag">{job.state}</span></div><p>{job.message}</p></Tile>}
    <Tile><div className="notice"><Icon name="lock"/><div><strong>Socket access stays private.</strong> Nexus does not expose Docker’s root-equivalent socket to the web process and does not add users to the Docker group. The sample binds only to server loopback at <code>127.0.0.1:8180</code>; network reachability is not assumed.</div></div></Tile>
  </div>;
}
type VirtualMachineAction = Extract<SetupAction, 'vm-host-install'|'vm-host-enable'|'vm-start'|'vm-shutdown'>;
const VM_ACTIONS: Record<VirtualMachineAction,{label:string;confirmation:string;description:string}> = {
  'vm-host-install': {label:'Install QEMU and libvirt',confirmation:'INSTALL QEMU AND LIBVIRT',description:'Install the fixed Debian 13 QEMU/libvirt package set. Nexus simulates the APT transaction first and refuses package removals or upgrades. APT downloads packages from your configured repositories.'},
  'vm-host-enable': {label:'Enable libvirt host',confirmation:'ENABLE LIBVIRT HOST',description:'Enable and start the detected libvirt socket so system guests can be managed after reboot.'},
  'vm-start': {label:'Start virtual machine',confirmation:'START VIRTUAL MACHINE',description:'Start this existing libvirt guest. Nexus will confirm that libvirt reports it running.'},
  'vm-shutdown': {label:'Shut down gracefully',confirmation:'SHUT DOWN VIRTUAL MACHINE GRACEFULLY',description:'Send this guest a normal ACPI shutdown request and wait for it to stop. This does not force power off; save work in the guest first.'}
};
function VirtualMachinesPage({owner,csrf}:{owner:boolean;csrf:string}) {
  const [virtualisation,setVirtualisation]=useState<VirtualisationStatus|null>(null);
  const [checkedAt,setCheckedAt]=useState<Date|null>(null);
  const [refreshing,setRefreshing]=useState(false);
  const [error,setError]=useState<string|null>(null);
  const [notice,setNotice]=useState<string|null>(null);
  const [job,setJob]=useState<SetupJob|null>(null);
  const [pending,setPending]=useState<{action:VirtualMachineAction;guest?:VirtualisationStatus['guests']['items'][number]}|null>(null);
  const [saving,setSaving]=useState(false);
  const load=useCallback(async()=>{
    if(!owner)return;
    setRefreshing(true);
    try{
      const next=await api.setupStatus();
      const observed=next.virtualisation;
      if(next.ok===true&&observed?.source==='local_dpkg_systemd_read_only'&&
         observed.scope==='qemu_libvirt_host_only'&&observed.data_simulated===false){
        setVirtualisation(observed);setError(null);
      }else{setVirtualisation(null);setError('Virtual machine status is unavailable. No host or guest state is being inferred.');}
      setJob(next.progress?.job??null);setCheckedAt(new Date());
    }catch(e){
      setVirtualisation(null);
      setError(e instanceof ApiError?`Virtual machine status unavailable (${e.code}).`:'Virtual machine status unavailable.');
      setCheckedAt(new Date());
    }finally{setRefreshing(false);}
  },[owner]);
  useEffect(()=>{void load();},[load]);
  useEffect(()=>{
    if(job?.state!=='running')return;
    const jobAction=job.action;
    const timer=window.setInterval(()=>{
      void api.setupStatus().then(next=>{
        const observed=next.virtualisation;
        if(observed?.source==='local_dpkg_systemd_read_only'&&observed.scope==='qemu_libvirt_host_only'&&observed.data_simulated===false){
          setVirtualisation(observed);setCheckedAt(new Date());
        }
        if(next.progress?.job)setJob(next.progress.job);
        else if(jobAction)setJob(current=>current?.action===jobAction?null:current);
      }).catch(()=>setError('The VM action is running, but its status could not be refreshed.'));
    },1800);
    return()=>window.clearInterval(timer);
  },[job?.action,job?.state]);
  const chooseAction=(action:VirtualMachineAction,guest?:VirtualisationStatus['guests']['items'][number])=>{
    setPending({action,guest});setNotice(null);setError(null);
  };
  const submitAction=async()=>{
    if(!owner||!pending||saving||job?.state==='running')return;
    setSaving(true);setError(null);setNotice(null);
    try{
      const args:Record<string,string|number>=pending.guest?{uuid:pending.guest.uuid}:{};
      const result=await api.setupAction(csrf,pending.action,args,'',VM_ACTIONS[pending.action].confirmation);
      setJob(result.job);setPending(null);
      setNotice('Action accepted. Nexus is checking the host or guest state.');
    }catch(e){setError(e instanceof ApiError?`Action could not be started (${e.code}).`:'Action could not be started.');}
    finally{setSaving(false);}
  };
  if(!owner)return <div className="content-stack"><Tile className="module-hero"><span className="eyebrow">VIRTUAL MACHINES · OWNER ACCESS</span><h2>Virtual machines</h2><p>Only the server owner can inspect or manage the virtualisation host and its guests.</p><div className="notice"><Icon name="lock"/><div>Sign in with the Nexus owner account to view local QEMU and libvirt status.</div></div></Tile></div>;
  const vm=virtualisation;
  const packageValues=vm?Object.values(vm.packages):[];
  const cleanInstall=Boolean(vm?.install_supported&&packageValues.length>0&&packageValues.every(item=>item.status==='not_installed')&&
    vm.libvirt.service_state==='not_installed'&&!vm.qemu.binary_present&&!vm.libvirt.virsh_present);
  const canEnable=Boolean(vm?.qemu.status==='installed'&&vm.libvirt.status==='installed'&&vm.libvirt.virsh_present&&vm.libvirt.service_state==='inactive');
  const canManageGuests=Boolean(vm?.guest_management_available&&['available','partial'].includes(vm.guests.status));
  const busy=job?.state==='running';
  const hostText=!vm?'Not checked':!vm.install_supported&&!vm.qemu.binary_present&&!vm.libvirt.virsh_present?'Unsupported install host':
    vm.libvirt.service_state==='active'?'Ready':vm.qemu.status==='partial'||vm.libvirt.status==='partial'?'Partial installation':
    vm.qemu.status==='not_installed'&&vm.libvirt.status==='not_installed'?'Not installed':`Host ${vm.libvirt.service_state.replaceAll('_',' ')}`;
  const tone:ComponentTone=hostText==='Ready'?'good':hostText==='Not installed'||hostText==='Unsupported install host'?'attention':hostText==='Not checked'?'unknown':'attention';
  const actionInfo=pending?VM_ACTIONS[pending.action]:null;
  return <div className="content-stack virtual-machines-page">
    <Tile className="module-hero">
      <div className="module-hero-top"><span className="eyebrow">VIRTUAL MACHINES · HOST &amp; GUESTS</span><button className="btn btn-light btn-small" type="button" onClick={()=>void load()} disabled={refreshing||busy}><Icon name="refresh" size={14}/>{refreshing?'Checking…':'Refresh status'}</button></div>
      <h2>Virtual machines</h2><p>Check the QEMU and libvirt host, then manage existing virtual machines. Nexus reads the local package and service state; it does not invent guest entries.</p>
      <small className="component-last-checked">{checkedAt?`Last checked ${timeLabel(checkedAt)}`:'Status has not been checked yet'}</small>
      {error&&<ErrorMessage message={error}/>} {notice&&<div className="notice"><Icon name="check"/><div>{notice}</div></div>}
    </Tile>
    <Tile>
      <div className="tile-title"><span><Icon name="server"/> Virtualisation host</span><span className={`component-state component-state-${tone}`}>{hostText}</span></div>
      <div className="vm-host-grid">
        <div className="vm-host-card"><small>QEMU</small><strong>{vm?.qemu.status==='installed'?`Installed · ${vm.qemu.version??'version unavailable'}`:vm?.qemu.status==='partial'?'Partial install':vm?.qemu.status==='not_installed'?'Not installed':'Status unavailable'}</strong><span>{vm?.qemu.binary_present?'System emulator detected':'qemu-system-x86_64 not detected'}</span></div>
        <div className="vm-host-card"><small>libvirt</small><strong>{vm?.libvirt.status==='installed'?`${vm.libvirt.service_state==='active'?'Running':'Installed · '+vm.libvirt.service_state.replaceAll('_',' ')}`:vm?.libvirt.status==='partial'?'Partial install':vm?.libvirt.status==='not_installed'?'Not installed':'Status unavailable'}</strong><span>{vm?.libvirt.service_unit??(vm?.libvirt.virsh_present?'No active systemd unit detected':'virsh client not detected')}</span></div>
        <div className="vm-host-card"><small>KVM acceleration</small><strong>{vm?.kvm_device==='present'?'Available':vm?.kvm_device==='not_present'?'Not detected':'Unknown'}</strong><span>{vm?.kvm_device==='present'?'/dev/kvm is present':vm?.kvm_device==='not_present'?'Guests may use slower software emulation':'Device check unavailable'}</span></div>
        <div className="vm-host-card"><small>Host support</small><strong>{vm?.install_supported?'Debian 13 · amd64 setup available':vm?.architecture&&vm?.install_supported===false?`${vm.architecture} · manual setup`:'Not confirmed'}</strong><span>Installation is limited to a clean Debian 13 amd64 host.</span></div>
      </div>
      {vm?.install_supported&&vm.qemu.status==='not_installed'&&vm.libvirt.status==='not_installed'&&cleanInstall&&<div className="vm-host-action"><div><strong>Set up this host</strong><p className="small-muted">Install QEMU, libvirt, command-line tools and virt-install. Packages are not upgraded and APT removals are blocked.</p></div><button className="btn btn-primary" type="button" disabled={busy} onClick={()=>chooseAction('vm-host-install')}>Install QEMU and libvirt</button></div>}
      {canEnable&&<div className="vm-host-action"><div><strong>Start guest management</strong><p className="small-muted">The packages are installed, but the libvirt host socket is stopped.</p></div><button className="btn btn-primary" type="button" disabled={busy} onClick={()=>chooseAction('vm-host-enable')}>Enable libvirt host</button></div>}
      {vm&&(vm.qemu.status==='partial'||vm.libvirt.status==='partial'||(!cleanInstall&&vm.install_supported&&vm.qemu.status!=='installed'&&vm.qemu.status!=='not_installed'))&&<div className="notice"><Icon name="alert"/><div>An existing or partial virtualisation setup was found. Nexus has paused automatic installation to avoid replacing or mixing with it. Review the host packages and services manually.</div></div>}
      {vm?.libvirt.service_state==='failed'&&<div className="notice"><Icon name="alert"/><div>The libvirt service is failed. Check the server’s system logs before trying to start guests.</div></div>}
    </Tile>
    <Tile>
      <div className="tile-title"><span><Icon name="vm"/> Existing virtual machines</span><span className="tag">{vm?.guests.count===null||vm?.guests.count===undefined?'Not checked':`${vm.guests.count} shown`}</span></div>
      {vm?.guests.status==='not_ready'&&<p className="small-muted">Guest inventory becomes available when the QEMU/libvirt host is installed and running.</p>}
      {vm?.guests.status==='unavailable'&&<div className="notice"><Icon name="alert"/><div>libvirt did not return a readable system guest list. No guests or power controls are shown.</div></div>}
      {canManageGuests&&vm&&vm.guests.items.length===0&&<div className="vm-empty"><Icon name="vm" size={24}/><strong>No virtual machines found</strong><p>There are no system libvirt guests to manage. Guest creation is the next VM setup step.</p></div>}
      {canManageGuests&&vm&&vm.guests.items.length>0&&<div className="vm-guest-grid">{vm.guests.items.map(guest=>{
        const guestTone:ComponentTone=guest.state==='running'?'good':guest.state==='shut_off'?'attention':'unknown';
        return <section className="vm-guest-card" key={guest.uuid}>
          <div className="vm-guest-heading"><div><strong>{guest.name}</strong><small>{guest.uuid}</small></div><span className={`component-state component-state-${guestTone}`}>{guest.state.replaceAll('_',' ')}</span></div>
          <div className="vm-guest-meta"><span><small>vCPU</small><strong>{guest.vcpus??'—'}</strong></span><span><small>Memory</small><strong>{guest.memory_mib===null?'—':`${guest.memory_mib} MiB`}</strong></span></div>
          {guest.state==='running'&&<button className="btn btn-light btn-small" type="button" disabled={busy} onClick={()=>chooseAction('vm-shutdown',guest)}>Shut down gracefully</button>}
          {(guest.state==='shut_off'||guest.state==='crashed')&&<button className="btn btn-light btn-small" type="button" disabled={busy} onClick={()=>chooseAction('vm-start',guest)}>Start virtual machine</button>}
        </section>;
      })}</div>}
      {vm?.guests.status==='partial'&&<p className="small-muted">Some guest details could not be read. Only individually observed guests are listed. {vm.guests.truncated?'The inventory is capped at 64 guests.':''}</p>}
      {vm?.guests.status==='available'&&vm.guests.truncated&&<p className="small-muted">The inventory is capped at 64 guests.</p>}
      <div className="notice"><Icon name="lock"/><div>Start and graceful shutdown require owner reauthentication and typed confirmation. Nexus never force-stops a guest. Guest creation, browser consoles, VM storage pools and backup/restore are not included yet.</div></div>
    </Tile>
    {actionInfo&&pending&&<Tile className="vm-confirm container-confirm"><div className="tile-title"><span><Icon name="shield"/> Confirm {actionInfo.label}</span><button type="button" className="text-action" onClick={()=>{setPending(null);}}>Cancel</button></div>
      <p className="small-muted">{actionInfo.description}</p>{pending.guest&&<p>Virtual machine: <strong>{pending.guest.name}</strong> · <code>{pending.guest.uuid}</code></p>}
      <div className="field-form"><p className="small-muted">Authorised by your current owner session.</p><button type="button" className={pending.action==='vm-shutdown'?'btn btn-danger':'btn btn-primary'} disabled={saving||busy} onClick={()=>void submitAction()}>{saving?'Submitting…':actionInfo.label}</button></div>
    </Tile>}
    {job&&<Tile className="setup-job"><div className="tile-title"><span><Icon name={job.state==='failed'?'alert':'clock'}/> Latest VM action</span><span className="tag">{job.state}</span></div><p>{job.message}</p></Tile>}
  </div>;
}

function percentage(value: number | null | undefined, status: string): string {
  if (status === 'warming_up') return 'Sampling…';
  return status === 'available' && typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 100
    ? `${value.toFixed(1)}%` : 'Unavailable';
}
function sizeText(bytes: number | null | undefined): string {
  return typeof bytes === 'number' && Number.isFinite(bytes) && bytes >= 0
    ? `${(bytes / 1073741824).toFixed(1)} GiB` : 'Unavailable';
}
function durationText(seconds: number | null | undefined): string {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) return 'Unavailable';
  const days = Math.floor(seconds / 86400), hours = Math.floor(seconds % 86400 / 3600), mins = Math.floor(seconds % 3600 / 60);
  return days ? `${days}d ${hours}h` : `${hours}h ${mins}m`;
}
function sensorValue(value: number | null | undefined, suffix: string, min = 0, max = 1e9): string {
  return typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max
    ? `${Number.isInteger(value) ? value : value.toFixed(1)} ${suffix}` : 'Unavailable';
}
function HostDetails({ metrics }: { metrics: HostTelemetry | null }) {
  const [expanded,setExpanded]=useState(false);
  const valid = metrics?.source === 'linux_kernel_read_only' && metrics.scope === 'nexus_host_only' && metrics.data_simulated === false;
  const threads = valid && Array.isArray(metrics.cpu_threads?.threads) ? metrics.cpu_threads.threads.filter(row=>
    row && Number.isSafeInteger(row.cpu) && row.cpu >= 0) : [];
  const graphics = valid && Array.isArray(metrics.graphics) ? metrics.graphics : [];
  return <details className="host-details" onToggle={event=>setExpanded(event.currentTarget.open)}><summary><span><Icon name="cpu" size={18}/> CPU &amp; graphics details</span><small>Live, read-only observations</small></summary>
    {expanded && <div className="host-details-body"><section aria-labelledby="thread-heading"><div className="detail-heading"><h3 id="thread-heading">Logical CPU threads</h3><span className="tag">{threads.length ? `${threads.length} shown` : 'Unavailable'}</span></div>
      <p className="detail-caption">Load is calculated from consecutive kernel samples. Reported scaling frequency may differ from the actual clock.</p>
      {threads.length ? <div className="thread-grid">{threads.map(row=>{
        const value=observedPercent(row.usage_percent,row.status);
        const frequency=typeof row.scaling_khz==='number' && Number.isFinite(row.scaling_khz) && row.scaling_khz>0 && row.scaling_khz<=20000000
          ? `${(row.scaling_khz / 1000).toFixed(0)} MHz` : 'Frequency unavailable';
        return <div className="thread-card" key={row.cpu}><div><span>CPU {row.cpu}</span><strong>{value===null ? (row.status==='warming_up' ? 'Sampling…' : 'Unavailable') : `${value.toFixed(1)}%`}</strong></div>
          <svg className="thread-track" viewBox="0 0 100 5" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="5" className="thread-track-bg"/>{value!==null&&<rect width={value} height="5" className="thread-track-fill"/>}</svg><small>{frequency}{row.governor ? ` · ${row.governor}` : ''}</small></div>;
      })}</div> : <p className="small-muted">No per-thread readings are available from the host.</p>}
      {valid && metrics.cpu_threads?.truncated && <p className="small-muted">Only the first 128 logical threads are shown.</p>}
    </section><section aria-labelledby="graphics-heading"><div className="detail-heading"><h3 id="graphics-heading">Graphics sensors</h3><span className="tag">Driver-reported</span></div>
      {graphics.length ? <div className="gpu-detail-list">{graphics.map(gpu=>{
        const s=gpu.sensors;
        const readings:[string,string][]=[['Graphics clock',sensorValue(s?.gfx_clock_mhz,'MHz')],['Memory clock',sensorValue(s?.memory_clock_mhz,'MHz')],
          ['GPU temperature',sensorValue(s?.gpu_temperature_celsius,'°C',-40,180)],['SoC power (average)',sensorValue(s?.reported_soc_power_w,'W')],
          ['Fan speed',sensorValue(s?.fan_rpm,'RPM')],['Memory activity',sensorValue(s?.memory_busy_percent,'%',0,100)]];
        return <div className="gpu-detail" key={gpu.device}><strong>{gpu.name || gpu.device}</strong><small>{gpu.driver || 'Driver unavailable'} · {gpu.device}</small>
          {gpu.driver==='amdgpu' ? <dl>{readings.map(([name,value])=><div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
            : <p className="small-muted">Detailed sensors are not available for this driver in this build.</p>}</div>;
      })}</div> : <p className="small-muted">{!valid ? 'No verified host sample is available.' : !Array.isArray(metrics.graphics) ? 'Graphics observations are unavailable.' : 'No supported graphics device was observed.'}</p>}
      <p className="detail-caption">AMD sensor availability depends on the driver and hardware. On APUs, reported SoC power can include the CPU.</p>
    </section></div>}
  </details>;
}
function HostSnapshot({ metrics, message, owner, onDownload, network, networkError, modules, children }: { metrics: HostTelemetry | null;
  message: string | null; owner: boolean; onDownload: () => void; network: NetworkLive | null; networkError: string | null; modules: Capability[] | null; children: ReactNode }) {
  const valid = metrics?.source === 'linux_kernel_read_only' && metrics.scope === 'nexus_host_only' && metrics.data_simulated === false;
  const [history,setHistory]=useState<HostPoint[]>([]);
  useEffect(()=>{setHistory(points=>addHostPoint(points,valid?metrics:null));},[metrics,valid]);
  const cpu = valid ? metrics.cpu : undefined;
  const memory = valid ? metrics.memory : undefined;
  const uptime = valid ? metrics.uptime : undefined;
  const storage = valid ? metrics.root_filesystem : undefined;
  const hardware = valid ? metrics.hardware : undefined;
  const graphics = valid && Array.isArray(metrics.graphics) ? metrics.graphics : [];
  const machine = [hardware?.manufacturer,hardware?.product].filter(Boolean).join(' · ');
  const team = cpuTeam(hardware?.cpu_vendor);
  type ReadingCard={key:string;name:string;icon:IconName;tone:string;label:string;note:string;detail?:string;value:number|null};
  const cards:ReadingCard[] = [
    {key:'cpu',name:'Processor',icon:'cpu',tone:team?.tone||'blue',label:cpu?percentage(cpu.usage_percent,cpu.status):'Unavailable',
      note:hardware?.cpu_model||'Processor model unavailable',detail:cpu?.logical_cores?cpu.logical_cores+' logical CPUs':'',value:observedPercent(cpu?.usage_percent,cpu?.status)},
    {key:'memory',name:'Memory',icon:'memory',tone:'violet',label:memory?.status==='available'?sizeText(memory.used_bytes)+' / '+sizeText(memory.total_bytes):'Unavailable',
      note:memory?.status==='available'?percentage(memory.usage_percent,memory.status):'Memory reading unavailable',
      detail:memory?.status==='available'&&memory.swap_total_bytes!=null?'Swap '+sizeText(memory.swap_used_bytes)+' / '+sizeText(memory.swap_total_bytes):'',value:observedPercent(memory?.usage_percent,memory?.status)}
  ];
  if(graphics.length){
    for(const gpu of graphics){
      cards.push({key:gpuKey(gpu),name:'GPU load',icon:'gpu',tone:'teal',label:percentage(gpu.usage_percent,gpu.status),
        note:gpu.name||gpu.device,detail:[gpu.driver,gpu.reported_vram_total_bytes!=null&&gpu.reported_vram_used_bytes!=null?'Reported VRAM '+sizeText(gpu.reported_vram_used_bytes)+' / '+sizeText(gpu.reported_vram_total_bytes):null].filter(Boolean).join(' · '),
        value:observedPercent(gpu.usage_percent,gpu.status)});
    }
  }else{
    cards.push({key:'graphics',name:'GPU load',icon:'gpu',tone:'teal',label:'Unavailable',note:valid&&Array.isArray(metrics.graphics)?'No supported DRM graphics device observed':'Graphics telemetry unavailable',value:null});
  }
  cards.push(
    {key:'storage',name:'System filesystem',icon:'storage',tone:'blue',label:storage?percentage(storage.usage_percent,storage.status):'Unavailable',
      note:storage?.status==='available'?sizeText(storage.available_bytes)+' available on /':'Root filesystem only',detail:storage?.status==='available'?sizeText(storage.total_bytes)+' total':'',value:observedPercent(storage?.usage_percent,storage?.status)},
    {key:'uptime',name:'Uptime',icon:'clock',tone:'teal',label:uptime?.status==='available'?durationText(uptime.seconds):'Unavailable',note:'Since last OS boot',value:null}
  );
  const renderCard=(card:ReadingCard)=>{
      const path=card.value!==null?trendPath(history,card.key):'';
      return <div className={'telemetry-tile host-metric host-'+card.tone} key={card.key}>
        <div className="host-metric-label"><Icon name={card.icon} size={17}/><span>{card.name}</span></div>
        <div className="host-metric-reading"><strong className={'telemetry-value'+(card.label==='Unavailable'?' host-unavailable':'')}>{card.label}</strong>
          {path&&<svg className="host-sparkline" viewBox="0 0 96 32" aria-hidden="true"><path d="M3 29H93M3 16H93M3 3H93" className="host-spark-grid"/><path d={path} className="host-spark-path"/></svg>}
        </div>
        <div className="host-metric-note" title={card.note}>{card.note}</div>
        {card.detail&&<small className="host-metric-detail">{card.detail}</small>}
        {card.value!==null&&<svg className="host-meter" viewBox="0 0 100 5" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="5" rx="2" className="host-meter-track"/><rect width={card.value} height="5" rx="2" className="host-meter-fill"/></svg>}
        {card.value!==null&&!path&&<small className="host-metric-detail">Collecting trend</small>}
      </div>;
  };
  const netValid=networkAvailable(network);
  const netState=netValid ? network!.physical_totals.status : 'unavailable';
  return <section className="telemetry-panel glass-host-panel" aria-label="Live host readings">
    {message ? <div className="error-note" role="status"><Icon name="alert" size={16}/><span><span>{message}</span> Check <code>sudo nexus-doctor core-check</code> on the server.</span></div> : null}
    <div className="telemetry-grid host-card-grid" aria-label="Live host telemetry">{cards.slice(0,2).map(renderCard)}
      <div className="telemetry-tile host-metric host-teal live-network-card"><div className="host-metric-label"><Icon name="network" size={17}/> Live network traffic</div>
        <div className="overview-live-rates"><div><strong><span aria-hidden="true">↓ </span><span>{mbps(netValid?network?.physical_totals.rx_mbps:null,netState)}</span></strong><small>Received</small></div><div><strong><span aria-hidden="true">↑ </span><span>{mbps(netValid?network?.physical_totals.tx_mbps:null,netState)}</span></strong><small>Sent</small></div></div><small className="host-metric-detail">Physical host interfaces only</small>{networkError&&<div className="metric-error" role="status">{networkError}</div>}
      </div>
      <div className="telemetry-tile host-metric host-teal"><div className="host-metric-label"><Icon name="backup" size={17}/> Protected computers</div><div className="host-metric-reading"><strong className="telemetry-value host-unavailable">Unavailable</strong></div><div className="host-metric-note">Individual backup status not connected</div><Status cap={modules?.find(cap=>cap.id==='backup')}/></div>
      <div className="telemetry-tile host-metric host-blue"><div className="host-metric-label"><Icon name="app" size={17}/> Applications</div><div className="host-metric-reading"><strong className="telemetry-value host-unavailable">Unavailable</strong></div><div className="host-metric-note">Running apps are not reported</div><Status cap={modules?.find(cap=>cap.id==='applications')}/></div>
    </div>
    {children}
    <div className="host-extra tile">
    <div className="host-identity"><div className="host-identity-icon"><Icon name="server" size={22}/></div><div className="host-identity-details"><span className="host-kicker">LIVE HOST READINGS</span><strong>{machine||'Nexus host'}</strong><p>{valid ? `${metrics.system?.os || 'OS unavailable'}${metrics.system?.debian_version?' · Release '+metrics.system.debian_version:''} · Kernel ${metrics.system?.kernel || 'unavailable'} · ${metrics.system?.architecture || 'architecture unknown'}` : 'Operating system details unavailable'}</p></div>{team&&<span className={'host-team host-team-'+team.tone} title={'Processor vendor: '+team.vendor}><Icon name="cpu" size={17}/><span>{team.name} <small>{team.vendor}</small></span></span>}<span className="tag host-sample-tag">{valid?'Latest sample':'No verified sample'}</span></div>
      <div className="host-other-grid" aria-label="Additional host readings">{cards.slice(2).map(renderCard)}</div>
      <div className="telemetry-bottom"><div className="telemetry-sensors"><strong>Temperatures</strong>{valid && metrics.temperatures?.status === 'available' && metrics.temperatures.readings.length > 0
      ? <div className="telemetry-readings host-sensor-readings">{metrics.temperatures.readings.slice(0,8).map((sensor,i)=><span key={`${sensor.label}-${i}`}>{sensor.label}: <strong>{Number.isFinite(sensor.celsius) ? sensor.celsius.toFixed(1) + '°C' : 'Unavailable'}</strong></span>)}</div>
      : <p className="small-muted">No accessible temperature sensors. This does not imply a cool or healthy system.</p>}</div>
      <div className="telemetry-services"><strong>Nexus services</strong>{valid ? <div className="telemetry-readings host-service-readings">{Object.entries(metrics.services || {}).map(([name,state])=><span key={name}><i className={'host-service-dot host-service-'+(state==='active'?'active':state==='failed'?'failed':'other')}/>{name}: <strong>{state === 'active' ? 'Running' : state === 'inactive' ? 'Inactive' : state === 'failed' ? 'Failed' : state === 'not_installed' ? 'Not installed' : state === 'activating' ? 'Starting' : state === 'deactivating' ? 'Stopping' : state === 'reloading' ? 'Reloading' : state === 'maintenance' ? 'Maintenance' : 'Unknown'}</strong></span>)}</div>
        : <p className="small-muted">Service status unavailable.</p>}</div></div>
    <HostDetails metrics={valid ? metrics : null}/>
    <div className="telemetry-foot"><span>{valid ? `Host-only sample · ${metrics.sampled_at}` : 'No verified host readings'} · Refresh ~5s · Trends from this browser session only</span>
      {owner && <button type="button" className="btn btn-subtle btn-small" onClick={onDownload}>Download redacted support report</button>}
    </div></div>
  </section>;
}
function mbps(rate: number | null | undefined, state?: string): string {
  if (state === 'warming_up') return 'Sampling…';
  if (state !== 'available' || rate === null || rate === undefined || !Number.isFinite(rate) || rate < 0) return 'Unavailable';
  return rate < 0.01 ? '<0.01 Mb/s' : `${rate.toFixed(rate >= 10 ? 1 : 2)} Mb/s`;
}
function networkAvailable(data: NetworkLive | null): boolean {
  return data?.source === 'linux_proc_net_dev' && data.scope === 'nexus_host_interfaces_only' &&
    data.data_simulated === false && Array.isArray(data.interfaces);
}
function TrafficSummary({live, error, compact=false, onOpen}: {live:NetworkLive|null;error:string|null;compact?:boolean;onOpen?:()=>void}) {
  const valid = networkAvailable(live);
  const state = valid ? live!.physical_totals.status : 'unavailable';
  return <Tile className="network-summary"><div className="tile-title"><span><Icon name="network"/> Live host network traffic</span><span className="tag">B009 · Physical NICs only</span></div>
    {error && <ErrorMessage message={error}/>}
    <div className="net-live-grid"><div className="net-live-rate"><span className="net-direction">↓ Received</span><strong>{mbps(valid ? live?.physical_totals.rx_mbps : null,state)}</strong></div>
      <div className="net-live-rate"><span className="net-direction">↑ Sent</span><strong>{mbps(valid ? live?.physical_totals.tx_mbps : null,state)}</strong></div></div>
    <div className="network-scope">{valid ? `Host-only network counters · ${live!.sampled_at}` : 'No verified host network sample'} · No client attribution or destination URLs</div>
    {compact && onOpen && <button type="button" className="text-action" onClick={onOpen}>View live and historic traffic <Icon name="arrow" size={16}/></button>}
  </Tile>;
}
function trafficVolume(bytes:number):string {
  if (!Number.isFinite(bytes) || bytes < 0) return 'Unavailable';
  return bytes >= 1e9 ? (bytes/1e9).toFixed(2)+' GB' : bytes >= 1e6 ? (bytes/1e6).toFixed(1)+' MB' : (bytes/1000).toFixed(1)+' kB';
}
function HistoryBars({history}: {history:NetworkHistory|null}) {
  const valid = history?.source === 'linux_proc_net_dev' && history.scope === 'nexus_host_interfaces_only' &&
    history.data_simulated === false && history.status === 'available' && Array.isArray(history.points);
  if (!valid || !history || history.points.length === 0) return <div className="net-empty" role="status">{history?.status === 'unavailable' ? 'History database unavailable.' : 'Collecting network history. No past traffic is being invented.'}</div>;
  const bucket = history.period === '24h' ? 1800 : 21600;
  const count = history.period === '24h' ? 48 : 28;
  const timestamp = Date.parse(history.sampled_at);
  const lastBucket = Number.isFinite(timestamp) ? Math.floor(timestamp/1000/bucket)*bucket : Math.max(...history.points.map(p=>p.start_epoch));
  const grouped = new Map<number,{rx:number;tx:number;covered:number}>();
  for (const p of history.points) {
    if (!Number.isFinite(p.start_epoch) || !Number.isFinite(p.rx_bytes) || !Number.isFinite(p.tx_bytes) ||
        !Number.isFinite(p.observed_seconds) || p.observed_seconds<=0 ||
        p.rx_bytes < 0 || p.tx_bytes < 0 || p.start_epoch > lastBucket + bucket) continue;
    const time = Math.floor(p.start_epoch/bucket)*bucket;
    const r=grouped.get(time)||{rx:0,tx:0,covered:0};
    r.rx+=p.rx_bytes;r.tx+=p.tx_bytes;r.covered+=p.observed_seconds;grouped.set(time,r);
  }
  const rows=Array.from({length:count},(_,i)=>{
    const t=lastBucket-(count-1-i)*bucket;
    return {t,volume:grouped.get(t)};
  });
  if(!rows.some(row=>row.volume)) return <div className="net-empty" role="status">No observed network data in this period.</div>;
  const max=Math.max(1,...rows.flatMap(x=>[x.volume?.rx||0,x.volume?.tx||0]));
  const sum=rows.reduce((x,v)=>({rx:x.rx+(v.volume?.rx||0),tx:x.tx+(v.volume?.tx||0)}),{rx:0,tx:0});
  const x=(index:number)=>5+470*index/(count-1);
  const y=(value:number)=>145-130*value/max;
  function path(direction:'rx'|'tx') {
    let connected=false;
    return rows.map((row,index)=>{
      if(!row.volume){connected=false;return '';}
      const point=`${x(index).toFixed(1)} ${y(row.volume[direction]).toFixed(1)}`;
      const result=(connected?'L':'M')+point;connected=true;return result;
    }).filter(Boolean).join(' ');
  }
  return <><div className="net-history-totals"><span>Received <strong>{trafficVolume(sum.rx)}</strong></span><span>Sent <strong>{trafficVolume(sum.tx)}</strong></span></div>
    <svg className="net-chart net-line-chart" viewBox="0 0 480 150" preserveAspectRatio="none" role="img" aria-label={`${history.period} host physical network traffic, received ${trafficVolume(sum.rx)}, sent ${trafficVolume(sum.tx)}`}>
      <path className="net-line-grid" d="M5 15H475 M5 58H475 M5 102H475 M5 145H475"/>
      <path className="net-line-rx" d={path('rx')}/><path className="net-line-tx" d={path('tx')}/>
      {rows.map(({t,volume},index)=>volume&&<g key={t}><title>{`${new Date(t*1000).toLocaleString('en-GB')}: ${trafficVolume(volume.rx)} received, ${trafficVolume(volume.tx)} sent`}</title><circle className="net-point-rx" cx={x(index)} cy={y(volume.rx)} r="2"/><circle className="net-point-tx" cx={x(index)} cy={y(volume.tx)} r="2"/></g>)}
    </svg>
    <div className="net-chart-scale"><span>{history.period === '24h' ? '24 hours ago' : '7 days ago'}</span><span>Now</span></div>
    <div className="net-legend"><span className="net-legend-rx"/> Received <span className="net-legend-tx"/> Sent <span>· Measured bytes per display interval, not destination traffic</span></div>
  </>;
}
function NetworkPage({live,history,period,onPeriod,error,checked}:{live:NetworkLive|null;history:NetworkHistory|null;period:'24h'|'7d';onPeriod:(p:'24h'|'7d')=>void;error:string|null;checked:Date|null}){
  const valid=networkAvailable(live);
  return <div className="content-stack"><div className="section-top"><div><span className="eyebrow">SERVER / NETWORK</span><h2>Traffic insights</h2></div><span className="last-checked">Last checked {timeLabel(checked)}</span></div>
    <TrafficSummary live={live} error={error}/>
    <Tile><div className="tile-title"><span><Icon name="clock"/> Historic host traffic</span><div className="net-periods" role="group" aria-label="History timeframe">
      <button type="button" aria-pressed={period==='24h'} onClick={()=>onPeriod('24h')}>24 hours</button><button type="button" aria-pressed={period==='7d'} onClick={()=>onPeriod('7d')}>7 days</button></div></div>
      <HistoryBars history={history?.period===period?history:null}/>
      <p className="small-muted">Persistent on-device SQLite history; 5-minute samples for 24h and hourly samples for 7d. The chart aggregates measured volumes into 30-minute / six-hour intervals. Gaps mean not measured, not zero traffic.</p>
    </Tile>
    <Tile><div className="tile-title"><span><Icon name="network"/> Network interfaces</span><span className="tag">Read-only, live sample</span></div>
      <div className="net-interface-table"><div className="net-interface-head"><span>Interface</span><span>Received</span><span>Sent</span><span>Accounting</span></div>
        {valid && live!.interfaces.length ? live!.interfaces.map(iface=><div className="net-interface-row" key={iface.name}>
          <div><strong>{iface.name}</strong><small>{iface.kind}</small></div><span>{mbps(iface.rx_mbps,iface.status)}</span><span>{mbps(iface.tx_mbps,iface.status)}</span>
          <span>{iface.physical_total?'Counted once':'Shown separately'}</span></div>) : <div className="net-empty">No network interfaces currently reported.</div>}
      </div><p className="small-muted">Physical-NIC totals exclude bridge/VLAN/bond/virtual overlays to avoid double-counting. Virtual-only traffic is not included in physical totals; interface names are read from the host only.</p></Tile>
    <Tile><div className="tile-title"><span><Icon name="shield"/> Web traffic and client breakdown</span><span className="tag">B036 · Not connected</span></div>
      <p className="small-muted">This server cannot determine whole-LAN client traffic, websites or source/destination pairs from its own NIC counters. A separately configured router/gateway flow exporter and privacy controls will be needed; no capture is enabled by Nexus.</p>
    </Tile>
  </div>;
}

function diskRate(value:number|null|undefined):string {
  if(typeof value!=='number'||!Number.isFinite(value)||value<0)return 'Unavailable';
  if(value<1024)return `${value.toFixed(0)} B/s`;
  if(value<1024**2)return `${(value/1024).toFixed(1)} KiB/s`;
  if(value<1024**3)return `${(value/1024**2).toFixed(1)} MiB/s`;
  return `${(value/1024**3).toFixed(1)} GiB/s`;
}
function DiskActivity({activity,name}:{activity:DiskInventory['disks'][number]['io_activity'];name:string}) {
  const ready=activity?.status==='available';
  const reading=(value:number|null|undefined)=>ready?diskRate(value):activity?.status==='warming_up'?'Sampling…':'Unavailable';
  const explanations:Record<string,string>={identity_unavailable:'A non-conflicting reported identity is required.',
    accounting_disabled:'Linux I/O accounting is disabled for this device.',accounting_unavailable:'Linux I/O accounting state is unavailable.',
    counter_unavailable:'Kernel I/O counters are unavailable.',device_changed:'The device changed while sampling.',device_unavailable:'The device is unavailable.',
    collector_error:'I/O collection is unavailable.'};
  const interval=activity?.interval_seconds;
  const hint=ready&&typeof interval==='number'&&Number.isFinite(interval)&&interval>=1&&interval<=120
    ? `Average over ${interval.toFixed(1)} seconds` : activity?.status==='warming_up'?'Collecting consecutive samples.':
      activity ? explanations[activity.reason]||'I/O activity is unavailable.' : 'I/O activity is not provided by Core.';
  return <div className="disk-activity" aria-label={`Block activity ${name}`}>
    <div><small>Read activity</small><strong>{reading(activity?.read_bytes_per_second)}</strong></div>
    <div><small>Write activity</small><strong>{reading(activity?.write_bytes_per_second)}</strong></div>
    <p>{hint}</p>
  </div>;
}
const STORAGE_ARM_CONFIRMATION='PREPARE STORAGE FORMAT';
const STORAGE_COMMIT_CONFIRMATION='FORMAT SELECTED DISKS';
function StorageFormatWizard({report,owner,csrf,onRefresh}:{report:DiskInventory|null;owner:boolean;csrf:string;onRefresh:()=>void}) {
  const [selectedIds,setSelectedIds]=useState<string[]>([]);
  const [filesystem,setFilesystem]=useState<'ext4'|'xfs'>('ext4');
  const [layout,setLayout]=useState<'independent'|'mergerfs'>('independent');
  const [backedUp,setBackedUp]=useState(false);
  const [authorization,setAuthorization]=useState<SetupStatus['storage_format_authorization']>(null);
  const [job,setJob]=useState<SetupJob|null>(null);
  const [step,setStep]=useState<1|2|3>(1);
  const [firstPhrase,setFirstPhrase]=useState('');
  const [firstPassword,setFirstPassword]=useState('');
  const [secondPhrase,setSecondPhrase]=useState('');
  const [secondPassword,setSecondPassword]=useState('');
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState<string|null>(null);
  const [notice,setNotice]=useState<string|null>(null);
  const candidates=owner&&!report?.inventory_truncated&&report?.status==='available'
    ?report.disks.filter(d=>d.identity_status==='unique_reported'&&!!d.stable_id&&
      /^(wwid|serial):[A-Za-z0-9_.:+-]{1,128}$/.test(d.stable_id)&&d.read_only===false&&d.removable===false&&
      ['candidate_unassigned_unverified','partitioned_or_formatted'].includes(d.assignment)&&
      d.mount_status!=='unknown'&&d.mountpoints.length===0&&
      d.partitions.every(partition=>partition.mount_status!=='unknown'&&partition.mountpoints.length===0)&&
      !(d.smart.status==='available'&&d.smart.health==='failed')):[];
  const selected=candidates.filter(d=>d.stable_id&&selectedIds.includes(d.stable_id));
  const plan=authorization?.plan??null;
  const size=(n:number|null)=>n===null?'Unknown':n>=1e12?(n/1e12).toFixed(2)+' TB':(n/1e9).toFixed(1)+' GB';
  const loadStatus=useCallback(async()=>{
    if(!owner)return;
    try{
      const next=await api.setupStatus();
      setAuthorization(next.storage_format_authorization??null);setJob(next.progress?.job??null);setError(null);
      const pending=next.storage_format_authorization;
      if(pending){setSelectedIds(pending.plan.stable_ids);setFilesystem(pending.plan.filesystem);setLayout(pending.layout);setStep(2);}
      else if(next.progress?.job?.action==='storage-format-commit'&&next.progress.job.state==='completed')setStep(3);
    }catch(e){setError(e instanceof ApiError?`Storage authorisation status unavailable (${e.code}).`:'Storage authorisation status unavailable.');}
  },[owner]);
  useEffect(()=>{void loadStatus();},[loadStatus]);
  useEffect(()=>{
    if(job?.state!=='running')return;
    const jobAction=job.action;
    const timer=window.setInterval(()=>{
      void api.setupStatus().then(next=>{
        const nextJob=next.progress?.job??null;
        if(next.storage_format_authorization)setAuthorization(next.storage_format_authorization);
        else if(!(nextJob?.action==='storage-format-commit'&&nextJob.state==='running'))setAuthorization(null);
        setJob(nextJob);
        if(next.storage_format_authorization){
          setSelectedIds(next.storage_format_authorization.plan.stable_ids);
          setFilesystem(next.storage_format_authorization.plan.filesystem);
          setLayout(next.storage_format_authorization.layout);
          setStep(2);
        }
        if(nextJob?.action===jobAction&&nextJob.state==='completed'&&jobAction==='storage-format-commit'){
          setAuthorization(null);setStep(3);setNotice('Format completed. The new filesystem is not mounted yet. Refresh the disk list, then mount it before configuring any mergerfs pool.');
          void onRefresh();
        }
        if(nextJob?.action===jobAction&&['failed','interrupted'].includes(nextJob.state)&&jobAction==='storage-format-commit'){
          setAuthorization(null);setStep(1);setNotice('Formatting stopped before completion. One or more disks may already have been formatted; refresh the inventory and inspect each selected disk before retrying.');
          void onRefresh();
        }
      }).catch(()=>setError('The storage operation is still running, but its status could not be refreshed.'));
    },1800);
    return()=>window.clearInterval(timer);
  },[job?.action,job?.state,onRefresh]);
  const toggleDisk=(stableId:string,checked:boolean)=>{
    setSelectedIds(current=>checked?(current.length<8?[...current,stableId]:current):current.filter(id=>id!==stableId));
    setNotice(null);setError(null);
  };
  const arm=async()=>{
    if(!backedUp||firstPhrase!==STORAGE_ARM_CONFIRMATION||!firstPassword||selected.length===0)return;
    setSaving(true);setError(null);setNotice(null);
    try{
      const result=await api.setupAction(csrf,'storage-format-arm',{
        stable_ids_json:JSON.stringify(selected.map(d=>d.stable_id)),filesystem,layout,backup_confirmed:'true'
      },firstPassword,STORAGE_ARM_CONFIRMATION);
      setJob(result.job);setFirstPhrase('');setFirstPassword('');setNotice('Read-only checks are running. No disk has been changed.');
    }catch(e){setError(e instanceof ApiError?`Could not prepare the reviewed disk plan (${e.code}).`:'Could not prepare the reviewed disk plan.');}
    finally{setSaving(false);}
  };
  const commit=async()=>{
    if(!plan||secondPhrase!==plan.confirmation_phrase||!secondPassword)return;
    setSaving(true);setError(null);setNotice(null);
    try{
      const result=await api.setupAction(csrf,'storage-format-commit',{
        plan_sha256:plan.plan_sha256,typed_confirmation:secondPhrase
      },secondPassword,STORAGE_COMMIT_CONFIRMATION);
      setJob(result.job);setSecondPhrase('');setSecondPassword('');setNotice('Final authorisation accepted. Nexus is rechecking all selected disks before writing.');
    }catch(e){setError(e instanceof ApiError?`Formatting was not started (${e.code}).`:'Formatting was not started.');}
    finally{setSaving(false);}
  };
  if(!owner)return null;
  const busy=job?.state==='running';
  const expires=authorization?new Date(authorization.expires_epoch*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'}):null;
  return <Tile className="storage-wizard" id="storage-setup-wizard">
    <div className="tile-title"><span><Icon name="storage"/> Set up storage</span><span className="tag">Owner only · two approvals</span></div>
    <p className="small-muted">Choose data drives, filesystem and how you plan to use the space. Nothing is formatted until the final review.</p>
    <div className="storage-wizard-steps" aria-label="Storage setup steps">
      <span className={step===1?'active':''}><i>1</i><small>Choose drives</small></span><span className={step===1?'active':''}><i>2</i><small>Choose layout</small></span><span className={step===2||step===3?'active':''}><i>3</i><small>Review &amp; format</small></span>
    </div>
    {error&&<div className="notice notice-error" role="alert"><Icon name="alert"/><div>{error}</div></div>}
    {notice&&<div className="notice" role="status"><Icon name={step===3?'check':'clock'}/><div>{notice}</div></div>}
    {job&&<div className="storage-job-state" role="status"><strong>{job.action==='storage-format-arm'?'Disk review':job.action==='storage-format-commit'?'Disk formatting':'Latest setup action'} · {job.state}</strong><span>{job.message}</span></div>}
    {!plan&&step!==3&&<>
      <div className="storage-wizard-heading"><div><strong>1 · Choose data drives</strong><small>Only drives with a unique reported ID and no observed mounts are selectable. Drives start unchecked.</small></div><span className="tag">{selected.length} selected · max 8</span></div>
      {report?.inventory_truncated&&<div className="disk-identity-warning"><Icon name="alert" size={16}/> Inventory is incomplete. Formatting is disabled until every disk identity can be checked.</div>}
      {candidates.length===0?<p className="storage-empty">No currently eligible data disks. Mounted, ambiguous, read-only, removable, SMART-failed and unknown-mount drives are excluded.</p>:
        <div className="storage-drive-grid">{candidates.map(d=>{
          const id=d.stable_id!;const checked=selectedIds.includes(id);const disabled=busy||(!checked&&selectedIds.length>=8);
          const layoutText=d.partitions.length?d.partitions.map(p=>`${p.name}: ${p.filesystem||'unknown filesystem'}${p.mountpoints.length?` · ${p.mountpoints.join(', ')}`:''}`).join(' · '):'No partitions observed';
          return <label className={`storage-drive-option${checked?' selected':''}`} key={id}>
            <input type="checkbox" checked={checked} disabled={disabled} onChange={event=>toggleDisk(id,event.currentTarget.checked)}/>
            <span className="storage-drive-copy"><strong>{d.model||d.name}</strong><small>{d.name} · {d.media.toUpperCase()} · {size(d.capacity_bytes)}</small>
              <small>{d.partitions.length?'Existing layout: '+layoutText:'No partition nodes observed; this does not prove the disk is blank.'}</small>
              <small className="storage-drive-id">Disk identity: <code>{id}</code></small></span>
          </label>;
        })}</div>}
      <div className="storage-choice-grid">
        <label className="storage-choice"><span><strong>2 · Filesystem</strong><small>Format one GPT partition on each selected drive.</small></span>
          <select value={filesystem} disabled={busy} onChange={event=>setFilesystem(event.target.value as 'ext4'|'xfs')}><option value="ext4">ext4 · broad compatibility</option><option value="xfs">XFS · large files and volumes</option></select></label>
        <fieldset className="storage-choice storage-layout-choice"><legend>3 · Planned storage layout</legend>
          <label className={layout==='independent'?'selected':''}><input type="radio" name="storage-layout-choice" checked={layout==='independent'} disabled={busy} onChange={()=>setLayout('independent')}/><span><strong>Separate drives</strong><small>EXT4 or XFS · no redundancy.</small></span></label>
          <label className={layout==='mergerfs'?'selected':''}><input type="radio" name="storage-layout-choice" checked={layout==='mergerfs'} disabled={busy} onChange={()=>setLayout('mergerfs')}/><span><strong>MergerFS pool</strong><small>Combine space, no redundancy. Configure after the filesystems are mounted.</small></span></label>
          <label className="storage-layout-unavailable" aria-disabled="true"><span><strong>ZFS mirror</strong><small>Unavailable in this release · not a backup.</small></span></label>
        </fieldset>
      </div>
      <div className="storage-zfs-note"><strong>ZFS mirror</strong><span>Not available in this build. This setup supports ext4/XFS and separate or later mergerfs use.</span></div>
      <div className="storage-arm-panel">
        <label className="storage-backup-confirm"><input type="checkbox" checked={backedUp} disabled={busy} onChange={event=>setBackedUp(event.currentTarget.checked)}/><span>I have checked these drive identities and made a separate backup of anything I need. Formatting permanently erases every selected drive.</span></label>
        <div className="storage-auth-fields"><label>Type <code>{STORAGE_ARM_CONFIRMATION}</code><input value={firstPhrase} disabled={busy} autoComplete="off" onChange={event=>setFirstPhrase(event.target.value)}/></label>
          <label>Current owner password<input type="password" value={firstPassword} disabled={busy} autoComplete="current-password" onChange={event=>setFirstPassword(event.target.value)}/></label>
          <button type="button" className="btn btn-primary" disabled={saving||busy||selected.length===0||!backedUp||firstPhrase!==STORAGE_ARM_CONFIRMATION||!firstPassword} onClick={()=>void arm()}>{saving||busy?'Checking…':'Review selected drives'}</button></div>
      </div>
    </>}
    {plan&&<div className="storage-final-review">
      <div className="storage-wizard-heading"><div><strong>Final review · second authorisation required</strong><small>This plan expires at {expires}. Disks are rechecked again immediately before any write.</small></div><span className="tag">{plan.filesystem.toUpperCase()} · {authorization?.layout==='mergerfs'?'mergerfs later':'separate volumes'}</span></div>
      <div className="storage-review-list">{plan.targets.map(target=><div key={target.stable_id}><strong>{target.model} · {target.path} · {size(target.size_bytes)}</strong><small>Identity <code>{target.stable_id}</code></small><small>Current layout: {target.old_layout}</small></div>)}</div>
      <p className="storage-format-warning"><strong>This is irreversible.</strong> Nexus replaces each selected disk's partition table with GPT and creates one {plan.filesystem.toUpperCase()} partition. The filesystem remains unmounted; a mergerfs pool is configured later.</p>
      <div className="storage-auth-fields storage-final-auth"><label>Type exactly <code>{plan.confirmation_phrase}</code><input value={secondPhrase} disabled={busy} autoComplete="off" onChange={event=>setSecondPhrase(event.target.value)}/></label>
        <label>Re-enter current owner password<input type="password" value={secondPassword} disabled={busy} autoComplete="current-password" onChange={event=>setSecondPassword(event.target.value)}/></label>
        <button type="button" className="btn btn-danger" disabled={saving||busy||secondPhrase!==plan.confirmation_phrase||!secondPassword} onClick={()=>void commit()}>{saving||busy?'Formatting…':'Authorise and format selected drives'}</button></div>
    </div>}
    {step===3&&!plan&&<div className="storage-complete-card"><Icon name="check"/><div><strong>Storage preparation complete</strong><span>Filesystem creation does not mount a drive or verify a backup. Refresh the inventory and follow the mount instructions before using the volumes.</span><button type="button" className="btn btn-light btn-small" onClick={()=>{setStep(1);setSelectedIds([]);setNotice(null);}}>Set up another drive</button></div></div>}
  </Tile>;
}

const DRIVE_EXTENDER_ARM_CONFIRMATION='REVIEW DRIVE EXTENDER CHANGE';
const DRIVE_EXTENDER_COMMIT_CONFIRMATION='APPLY DRIVE EXTENDER CHANGE';
const DRIVE_EXTENDER_SERVICES=[
  ['backups','Backups'],['docker','Docker'],['virtual-machines','Virtual machines'],['media','Media']
] as const;
function DriveExtenderManager({report,owner,csrf,onRefresh}:{report:DiskInventory|null;owner:boolean;csrf:string;onRefresh:()=>void}) {
  const [status,setStatus]=useState<SetupStatus['drive_extender']>(undefined);
  const [mergerfs,setMergerfs]=useState<SetupStatus['mergerfs']>(undefined);
  const [authorization,setAuthorization]=useState<SetupStatus['drive_extender_authorization']>(null);
  const [job,setJob]=useState<SetupJob|null>(null);
  const [pendingReview,setPendingReview]=useState<{operation:'import'|'pool'|'allocation'|'recover';request:Record<string,unknown>}|null>(null);
  const [importKey,setImportKey]=useState('');
  const [poolIds,setPoolIds]=useState<string[]>([]);
  const [allocationTargets,setAllocationTargets]=useState<Record<string,string>>({});
  const [snapshotId,setSnapshotId]=useState('');
  const [firstPhrase,setFirstPhrase]=useState('');
  const [firstPassword,setFirstPassword]=useState('');
  const [secondPhrase,setSecondPhrase]=useState('');
  const [secondPassword,setSecondPassword]=useState('');
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState<string|null>(null);
  const [notice,setNotice]=useState<string|null>(null);
  const importCandidates=owner&&report?.status==='available'&&!report.inventory_truncated
    ?report.disks.filter(d=>d.identity_status==='unique_reported'&&!!d.stable_id&&
      /^(wwid|serial):[A-Za-z0-9_.:+-]{1,128}$/.test(d.stable_id)&&d.read_only===false&&d.removable===false&&
      !(d.smart.status==='available'&&d.smart.health==='failed')).flatMap(d=>d.partitions
        .filter(p=>['ext4','xfs'].includes(p.filesystem)&&!!p.filesystem_uuid&&
          p.mount_status==='unmounted_in_service_namespace'&&p.mountpoints.length===0)
        .map(p=>({key:`${d.stable_id}|${p.filesystem_uuid}`,stableId:d.stable_id!,uuid:p.filesystem_uuid!,
          model:d.model||d.name,disk:d.name,filesystem:p.filesystem,size:p.size_bytes})))
    :[];
  const imported=status?.drives??[];
  const readyDrives=imported.filter(d=>d.valid);
  const snapshots=status?.recovery?.snapshots??[];
  const validationErrors=status?.errors??[];
  const busy=job?.state==='running';
  const workflowStep=authorization?3:imported.length?2:1;
  const formatCapacity=(bytes:number)=>bytes>=1e12?`${(bytes/1e12).toFixed(2)} TB`:bytes>=1e9?`${(bytes/1e9).toFixed(1)} GB`:`${(bytes/1024**3).toFixed(1)} GiB`;
  const rawCapacity=readyDrives.reduce((total,drive)=>total+(drive.size_bytes??0),0);
  const filesystemSummary=[...new Set(readyDrives.map(drive=>drive.filesystem.toUpperCase()))].join(' / ')||'Not selected';
  const operationLabel=(operation:string)=>({import:'Import existing filesystem',pool:'Create mergerfs pool',
    allocation:'Allocate application storage',recover:'Recover storage configuration'}[operation]||'Drive Extender change');
  const refresh=useCallback(async()=>{
    if(!owner)return;
    try{
      const next=await api.setupStatus();
      setStatus(next.drive_extender);setMergerfs(next.mergerfs);setAuthorization(next.drive_extender_authorization??null);
      setAllocationTargets(Object.fromEntries(Object.entries(next.drive_extender?.allocations??{}).map(([key,value])=>[key,value.target])));
      setJob(next.progress?.job??null);setError(null);
    }catch(e){setError(e instanceof ApiError?`Drive Extender status unavailable (${e.code}).`:'Drive Extender status unavailable.');}
  },[owner]);
  useEffect(()=>{void refresh();},[refresh]);
  useEffect(()=>{
    if(!busy||!['storage-drive-arm','storage-drive-commit','mergerfs-install'].includes(job?.action||''))return;
    const action=job!.action;
    const timer=window.setInterval(()=>{
      void api.setupStatus().then(next=>{
        const latest=next.progress?.job??null;
        setStatus(next.drive_extender);setMergerfs(next.mergerfs);
        if(latest?.action==='storage-drive-commit'&&latest.state!=='running'){
          setAllocationTargets(Object.fromEntries(Object.entries(next.drive_extender?.allocations??{}).map(([key,value])=>[key,value.target])));
        }
        if(next.drive_extender_authorization)setAuthorization(next.drive_extender_authorization);
        else if(!(latest?.action==='storage-drive-commit'&&latest.state==='running'))setAuthorization(null);
        setJob(latest);
        if(latest?.action===action&&latest.state==='completed'){
          if(action==='storage-drive-commit'){
            setAuthorization(null);setSecondPhrase('');setSecondPassword('');
            setNotice('The reviewed storage change completed. Check the validation status and disk inventory below.');
            void onRefresh();
          } else if(action==='storage-drive-arm') {
            setNotice('The read-only review is complete. Review the generated plan and confirmation phrase below.');
          } else {
            setNotice('MergerFS installation completed. Refresh the pool setup when package status updates.');
          }
        }
        if(latest?.action===action&&['failed','interrupted'].includes(latest.state)){
          if(action==='storage-drive-commit')setAuthorization(null);
          setNotice(action==='storage-drive-commit'
            ?'The change stopped or could not be verified. Refresh status and review the saved recovery snapshots before retrying.'
            :'The request did not complete. Review the current status before retrying.');
          if(action==='storage-drive-commit')void onRefresh();
        }
      }).catch(()=>setError('The storage action is running, but its status could not be refreshed.'));
    },1800);
    return()=>window.clearInterval(timer);
  },[busy,job?.action,job?.state,onRefresh]);
  const arm=async(operation:'import'|'pool'|'allocation'|'recover',request:Record<string,unknown>)=>{
    if(!firstPassword||firstPhrase!==DRIVE_EXTENDER_ARM_CONFIRMATION)return;
    setSaving(true);setError(null);setNotice(null);
    try{
      const result=await api.setupAction(csrf,'storage-drive-arm',{
        operation,request_json:JSON.stringify(request)
      },firstPassword,DRIVE_EXTENDER_ARM_CONFIRMATION);
      setJob(result.job);setFirstPassword('');setFirstPhrase('');setPendingReview(null);
      setNotice('Read-only checks are running. No filesystem or pool configuration has been changed.');
    }catch(e){setError(e instanceof ApiError?`Could not prepare a storage review (${e.code}).`:'Could not prepare a storage review.');}
    finally{setSaving(false);}
  };
  const commit=async()=>{
    const plan=authorization?.plan;
    if(!plan||!secondPassword||secondPhrase!==plan.confirmation_phrase)return;
    setSaving(true);setError(null);setNotice(null);
    try{
      const result=await api.setupAction(csrf,'storage-drive-commit',{
        plan_sha256:plan.plan_sha256,typed_confirmation:secondPhrase
      },secondPassword,DRIVE_EXTENDER_COMMIT_CONFIRMATION);
      setJob(result.job);setSecondPassword('');setSecondPhrase('');
      setNotice('Second authorisation accepted. Nexus is rechecking the live disk and saved configuration.');
    }catch(e){setError(e instanceof ApiError?`The reviewed change was not applied (${e.code}).`:'The reviewed change was not applied.');}
    finally{setSaving(false);}
  };
  const installMergerfs=async()=>{
    setSaving(true);setError(null);setNotice(null);
    try{
      const result=await api.setupAction(csrf,'mergerfs-install',{},'', 'INSTALL MERGERFS FOR OPTIONAL POOLING');
      setJob(result.job);setNotice('MergerFS and fuse3 installation started.');
    }catch(e){setError(e instanceof ApiError?`MergerFS could not be installed (${e.code}).`:'MergerFS could not be installed.');}
    finally{setSaving(false);}
  };
  if(!owner)return null;
  const plan=authorization?.plan??null;
  const expires=authorization?new Date(authorization.expires_epoch*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}):null;
  const selectedImport=importCandidates.find(item=>item.key===importKey);
  const poolAvailable=mergerfs?.package_status==='installed';
  const targets=[...readyDrives.map(d=>({value:d.stable_id,label:`${d.model} · ${d.mountpoint}`})),
    ...(status?.pool?.valid?[{value:'pool',label:`MergerFS pool · ${status.pool.mountpoint}`}]:[])];
  return <Tile className="drive-extender-manager">
    <div className="tile-title"><span><Icon name="storage"/> Drive Extender</span><span className={`tag ${status?.valid===false?'disk-state-failed':''}`}>{status?.state??'Checking status'}</span></div>
    <p className="small-muted">Import existing ext4/XFS filesystems without formatting, add persistent mounts, combine imported drives with mergerfs, and reserve destinations for backups, Docker, virtual machines and media. Storage changes require two owner password checks and an exact review phrase.</p>
    <div className="drive-extender-top">
      <div className="drive-extender-stepper" aria-label="Storage setup steps">
        <div className={workflowStep===1?'active':''}><span>1</span><strong>Choose drives</strong></div>
        <div className={workflowStep===2?'active':''}><span>2</span><strong>Choose layout</strong></div>
        <div className={workflowStep===3?'active':''}><span>3</span><strong>Review changes</strong></div>
      </div>
      <aside className="drive-extender-summary" aria-label="Storage setup summary">
        <h3>Setup summary</h3>
        <div><Icon name="storage"/><span>{readyDrives.length} imported {readyDrives.length===1?'drive':'drives'}</span></div>
        <div><Icon name="server"/><span>{rawCapacity?`${formatCapacity(rawCapacity)} raw capacity`:'No imported capacity yet'}</span></div>
        <div><Icon name="app"/><span>{status?.pool?.valid?'MergerFS pool':'Separate drives'}</span></div>
        <div><Icon name="cpu"/><span>{filesystemSummary}</span></div>
        <div className="drive-extender-protected"><Icon name="check"/><span>System disk excluded</span></div>
      </aside>
    </div>
    {error&&<div className="notice notice-error" role="alert"><Icon name="alert"/><div>{error}</div></div>}
    {notice&&<div className="notice" role="status"><Icon name="clock"/><div>{notice}</div></div>}
    {job&&['storage-drive-arm','storage-drive-commit','mergerfs-install'].includes(job.action)&&<div className="storage-job-state" role="status"><strong>{job.action==='storage-drive-arm'?'Storage review':job.action==='storage-drive-commit'?'Applying storage change':'MergerFS setup'} · {job.state}</strong><span>{job.message}</span></div>}
    {validationErrors.length>0&&<div className="drive-extender-validation"><strong>{status?.state==='invalid'?'Configuration needs recovery':'Storage validation'}</strong><ul>{validationErrors.map((item,index)=><li key={index}>{item}</li>)}</ul></div>}
    {status?.state==='invalid'&&<p className="storage-format-warning"><strong>New changes are paused.</strong> Use a valid saved recovery snapshot below to restore the Nexus storage configuration, or inspect the disks and configuration manually.</p>}
    <div className="drive-extender-grid">
      <section className="drive-extender-panel">
        <h3>Import an existing disk</h3>
        <p>Select an unmounted ext4 or XFS partition. Nexus creates a UUID-based persistent systemd mount; it never formats or moves files.</p>
        {importCandidates.length===0?<small>No eligible unmounted ext4/XFS filesystem was observed. Refresh disk inventory after connecting a drive.</small>:
          <div className="drive-extender-candidate-list" role="radiogroup" aria-label="Existing filesystems to import">{importCandidates.map(item=><label className={`drive-extender-candidate${importKey===item.key?' selected':''}`} key={item.key}>
            <input type="radio" name="drive-extender-import" value={item.key} checked={importKey===item.key} disabled={busy||!!plan||!!pendingReview||status?.state==='invalid'} onChange={()=>setImportKey(item.key)}/>
            <span className="drive-extender-device-icon"><Icon name="storage" size={19}/></span>
            <span className="drive-extender-candidate-copy"><strong>{item.model} · {item.size===null?'Capacity unknown':formatCapacity(item.size)}</strong><small>{item.disk} · {item.filesystem.toUpperCase()} · UUID {item.uuid}</small></span>
            <span className="drive-extender-preserve">Existing data · no format</span>
          </label>)}</div>}
        <button type="button" className="btn btn-primary" disabled={busy||saving||!!plan||!!pendingReview||!selectedImport||status?.state==='invalid'}
          onClick={()=>selectedImport&&setPendingReview({operation:'import',request:{stable_id:selectedImport.stableId,filesystem_uuid:selectedImport.uuid}})}>Review import</button>
      </section>
      <section className="drive-extender-panel">
        <h3>Create a mergerfs pool</h3>
        <p>Choose two or more imported physical drives. Existing files stay on their current drives; a pool is not redundancy.</p>
        {!poolAvailable&&<div className="drive-extender-install"><span>MergerFS and fuse3 are needed before pooling.</span><button type="button" className="btn btn-light btn-small" disabled={busy||saving||!!plan||!!pendingReview} onClick={()=>void installMergerfs()}>Install MergerFS</button></div>}
        <fieldset className="drive-extender-checks"><legend>Pool members · different physical disks</legend>{readyDrives.length===0?<small>Import and validate at least two disks first.</small>:readyDrives.map(d=><label key={d.stable_id}><input type="checkbox" checked={poolIds.includes(d.stable_id)} disabled={busy||!!plan||!!pendingReview||!poolAvailable||status?.state==='invalid'} onChange={event=>setPoolIds(current=>event.currentTarget.checked?[...current,d.stable_id]:current.filter(id=>id!==d.stable_id))}/><span>{d.model} · {d.mountpoint}</span></label>)}</fieldset>
        <button type="button" className="btn btn-primary" disabled={busy||saving||!!plan||!!pendingReview||!poolAvailable||poolIds.length<2||status?.state==='invalid'} onClick={()=>setPendingReview({operation:'pool',request:{stable_ids:poolIds}})}>Review pool</button>
      </section>
      <section className="drive-extender-panel">
        <h3>Allocate application storage</h3>
        <p>Choose a managed drive or validated pool for each service. Nexus reserves the directories and records the assignments; it does not move existing application data.</p>
        {DRIVE_EXTENDER_SERVICES.map(([key,label])=><label className="drive-extender-allocation" key={key}>{label}<select value={allocationTargets[key]||''} disabled={busy||!!plan||!!pendingReview||targets.length===0||status?.state==='invalid'} onChange={event=>setAllocationTargets(current=>({...current,[key]:event.target.value}))}>
          <option value="">Leave unassigned</option>{targets.map(target=><option key={target.value} value={target.value}>{target.label}</option>)}
        </select></label>)}
        <button type="button" className="btn btn-primary" disabled={busy||saving||!!plan||!!pendingReview||Object.values(allocationTargets).every(value=>!value)||status?.state==='invalid'} onClick={()=>setPendingReview({operation:'allocation',request:{allocations:Object.fromEntries(Object.entries(allocationTargets).filter(([,target])=>!!target))}})}>Review allocations</button>
        {Object.keys(status?.allocations??{}).length>0&&<ul className="drive-extender-live-list">{Object.entries(status!.allocations).map(([key,value])=><li key={key}><strong>{key.replace('-',' ')}:</strong> {value.path} · {value.status.replaceAll('_',' ')} · {value.service_user}{value.owner?` owns it`:' owner pending'}</li>)}</ul>}
      </section>
      <section className="drive-extender-panel">
        <h3>Recover storage configuration</h3>
        <p>Restore a root-owned saved configuration and its Nexus-managed mount/pool units. Recovery never formats disks or moves user files.</p>
        <label>Saved snapshot<select value={snapshotId} disabled={busy||!!plan||!!pendingReview||snapshots.length===0} onChange={event=>setSnapshotId(event.target.value)}>
          <option value="">Choose a recovery snapshot</option>{snapshots.map(item=><option key={item.snapshot_id} value={item.snapshot_id}>{new Date(item.created_epoch*1000).toLocaleString()} · {item.operation} · {item.snapshot_id}</option>)}
        </select></label>
        {snapshots.length===0&&<small>No saved Drive Extender recovery snapshot is available yet.</small>}
        <button type="button" className="btn btn-light" disabled={busy||saving||!!plan||!!pendingReview||!snapshotId} onClick={()=>setPendingReview({operation:'recover',request:{snapshot_id:snapshotId}})}>Review recovery</button>
      </section>
    </div>
    {imported.length>0&&<details className="drive-extender-inventory"><summary>Managed drives and pool validation</summary>
      <ul>{imported.map(d=><li key={d.stable_id}><strong>{d.model}</strong> · {d.filesystem.toUpperCase()} · {d.mountpoint} · {d.available_bytes===null?'free space unavailable':`${(d.available_bytes/1024**3).toFixed(1)} GiB free`} · {d.valid?'validated':d.status}</li>)}</ul>
      {status?.pool&&<p><strong>MergerFS:</strong> {status.pool.mountpoint} · {status.pool.status} · {status.pool.members.length} members</p>}
    </details>}
    {pendingReview&&!plan&&<div className="drive-extender-auth-review">
      <div className="storage-wizard-heading"><div><strong>First authorisation · {operationLabel(pendingReview.operation)}</strong><small>This step runs read-only checks and creates a five-minute review plan.</small></div></div>
      <div className="storage-auth-fields"><label>Type <code>{DRIVE_EXTENDER_ARM_CONFIRMATION}</code><input value={firstPhrase} disabled={busy||saving} autoComplete="off" onChange={event=>setFirstPhrase(event.target.value)}/></label>
        <label>Current owner password<input type="password" value={firstPassword} disabled={busy||saving} autoComplete="current-password" onChange={event=>setFirstPassword(event.target.value)}/></label>
        <button type="button" className="btn btn-primary" disabled={busy||saving||firstPhrase!==DRIVE_EXTENDER_ARM_CONFIRMATION||!firstPassword} onClick={()=>void arm(pendingReview.operation,pendingReview.request)}>{busy||saving?'Checking…':'Prepare read-only review'}</button>
        <button type="button" className="btn btn-light" disabled={busy||saving} onClick={()=>{setPendingReview(null);setFirstPhrase('');setFirstPassword('');}}>Cancel review</button></div>
    </div>}
    {plan&&<div className="drive-extender-final-review">
      <div className="storage-wizard-heading"><div><strong>Final review · second authorisation required</strong><small>This plan expires at {expires}; disks and configuration are checked again before changes.</small></div><span className="tag">{operationLabel(authorization!.operation)}</span></div>
      <pre>{JSON.stringify(plan.observations,null,2)}</pre>
      <div className="storage-auth-fields storage-final-auth">
        <label>Type exactly <code>{plan.confirmation_phrase}</code><input value={secondPhrase} disabled={busy||saving} autoComplete="off" onChange={event=>setSecondPhrase(event.target.value)}/></label>
        <label>Re-enter current owner password<input type="password" value={secondPassword} disabled={busy||saving} autoComplete="current-password" onChange={event=>setSecondPassword(event.target.value)}/></label>
        <button type="button" className="btn btn-danger" disabled={busy||saving||secondPhrase!==plan.confirmation_phrase||!secondPassword} onClick={()=>void commit()}>{busy||saving?'Applying…':'Authorise reviewed change'}</button>
      </div>
    </div>}
    <p className="small-muted drive-extender-foot">Supported filesystems: ext4 and XFS. MergerFS combines file paths but provides no redundancy. Import, pool and allocation setup do not copy or relocate user data. Check the validation state and keep an independent backup.</p>
  </Tile>;
}

function DiskInventoryPage({report,error,targets,targetError,smb,smbError,owner,csrf,onRefresh}:{report:DiskInventory|null;error:string|null;targets:BackupTargets|null;targetError:string|null;smb:SmbServiceStatus|null;smbError:string|null;owner:boolean;csrf:string;onRefresh:()=>void}) {
  const [selectedMount,setSelectedMount] = useState('');
  const [minimumFreeGiB,setMinimumFreeGiB] = useState('100');
  const [diskFilter,setDiskFilter] = useState('');
  // A mount disappearing during refresh must never remain a selectable target.
  const currentMount = targets?.mounts.some(mount => mount.mountpoint === selectedMount) ? selectedMount : '';
  const review = reviewObservedTarget(targets,currentMount,minimumFreeGiB);
  const size=(n:number|null)=>n===null?'Unknown':n>=1e12?(n/1e12).toFixed(2)+' TB':(n/1e9).toFixed(1)+' GB';
  const smartLabel=(d:DiskInventory['disks'][number])=>
    d.smart.status==='standby'?'Sleeping · not probed':
    d.smart.status!=='available'?'SMART unavailable':
    d.smart.health==='passed'?'SMART reports passed':
    d.smart.health==='failed'?'SMART reports failed':'SMART verdict unavailable';
  const role=(assignment:string)=>assignment==='mounted'?'Mounted filesystem detected':
    assignment==='partitioned_or_formatted'?'Partitioned / formatted':
    assignment==='candidate_unassigned_unverified'?'Possibly unused · unverified':'Assignment unknown';
  const observed=report?.status==='available' && Array.isArray(report.disks) ? report.disks : null;
  const identityConflicts=observed?.filter(d=>d.identity_status==='duplicate_reported_id').length ?? 0;
  const smartFailed=observed?.filter(d=>d.smart.status==='available' && d.smart.health==='failed').length ?? 0;
  const smartUnknown=observed?.filter(d=>d.smart.status!=='available' || d.smart.health==='unknown').length ?? 0;
  const normalizedDiskFilter=diskFilter.trim().toLocaleLowerCase();
  const filteredDisks=observed?.filter(d=>!normalizedDiskFilter ||
    [d.model || '',d.name,d.media,d.filesystem,role(d.assignment),smartLabel(d)].join(' ').toLocaleLowerCase().includes(normalizedDiskFilter)) ?? [];
  const jumpToBackupPreflight=()=>{
    const target=document.getElementById('backup-destination-preflight');
    target?.scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'});
    target?.focus({preventScroll:true});
  };
  return <div className="content-stack disk-management-page">
    <div className="section-top"><div><span className="eyebrow">SERVER STORAGE</span><h2>Drive Extender</h2></div><div className="disk-top-actions"><span className="tag">{report?.device_count ?? '—'} detected disks</span><button type="button" className="btn btn-primary disk-review-button" aria-controls="backup-destination-preflight" onClick={jumpToBackupPreflight}>Review backup destinations</button></div></div>
    <StorageFormatWizard report={report} owner={owner} csrf={csrf} onRefresh={onRefresh}/>
    <DriveExtenderManager report={report} owner={owner} csrf={csrf} onRefresh={onRefresh}/>
    <Tile>
      <div className="tile-title"><span><Icon name="storage"/> Host disk inventory</span><span className="tag">{report?.device_count ?? '—'}{report?.inventory_truncated ? '+' : ''} disks</span></div>
      <ErrorMessage message={error}/>
      <p className="small-muted">Linux sysfs and udev metadata. SMART probe: <strong>{report?.smart_monitoring==='enabled'?'Recent observations':report?.smart_monitoring==='stale'?'Stale · not trusted':'Not available'}</strong>. Mount locations are only those visible inside the Nexus Core service namespace.</p>
      {report?.status==='unavailable' && <p className="small-muted">The kernel block inventory is unavailable. No disks are being inferred.</p>}
      {report?.inventory_truncated && <div className="notice inventory-warning" role="status"><Icon name="alert" size={18}/><span>Disk inventory is incomplete. Identity uniqueness and SMART association cannot be verified for the displayed disks.</span></div>}
      {report?.io_activity_status==='omitted_large_inventory' && <p className="small-muted">Disk activity is unavailable because this inventory exceeds the response size limit.</p>}
      {observed && <div className="inventory-summary" aria-label="Summary of displayed disks">
        <div><small>Displayed disks</small><strong>{observed.length}</strong></div>
        <div><small>Identity conflicts</small><strong>{identityConflicts}</strong></div>
        <div><small>SMART reports failed</small><strong>{smartFailed}</strong></div>
        <div><small>SMART unverified</small><strong>{smartUnknown}</strong></div>
      </div>}
      {observed && <p className="small-muted">Counts describe only the displayed observations. A reported ID or SMART pass does not verify a disk or backup.</p>}
      {observed && <div className="disk-inventory-toolbar">
        <label className="disk-search"><span>Find a disk</span><input type="search" value={diskFilter} onChange={event=>setDiskFilter(event.target.value)} placeholder="Model, device, filesystem or status"/></label>
        <span className="disk-search-count" role="status" aria-live="polite">{filteredDisks.length} of {observed.length} disks shown</span>
        {diskFilter && <button type="button" className="btn btn-light btn-small" onClick={()=>setDiskFilter('')}>Clear</button>}
      </div>}
      <div className="disk-list disk-inventory-list" aria-label="Connected disk inventory">
        {filteredDisks.map(d=><article className="disk-item" key={d.name}>
          <div className="disk-heading"><div><strong>{d.model || d.name}</strong><div className="small-muted">{d.name} · {d.media.toUpperCase()} · {size(d.capacity_bytes)} · {d.partitions.length} partitions</div></div>
            <span className={d.smart.status==='available' && d.smart.health==='failed'?'disk-state disk-state-failed':
              d.smart.status==='available' && d.smart.health==='passed'?'disk-state disk-state-passed':'disk-state'}>{smartLabel(d)}</span></div>
          <div className="disk-facts">
            <div><small>SMART temperature</small><strong>{d.smart.status==='available' && d.smart.temperature_c!==null?`${d.smart.temperature_c} °C`:'Unavailable'}</strong></div>
            <div><small>Disk identity</small><strong>{d.identity_status==='unique_reported'?'Reported · verify':d.identity_status==='duplicate_reported_id'?'Duplicate ID':d.identity_status==='inventory_incomplete'?'Inventory incomplete':'ID unavailable'}</strong></div>
            <div><small>Storage use</small><strong>{role(d.assignment)}</strong></div>
          </div>
          <DiskActivity activity={d.io_activity} name={d.name}/>
          {d.identity_status==='duplicate_reported_id' && <p className="disk-identity-warning"><Icon name="alert" size={16}/> Duplicate {d.identity_conflicts?.length ? d.identity_conflicts.map(x=>x==='wwid'?'WWID':'serial').join(' and ') : 'hardware identifier'} reported. SMART association is withheld until the conflict is resolved.</p>}
          <details className="disk-details"><summary>Disk and filesystem details</summary>
            <div className="disk-detail-content">
              <p><strong>Reported ID:</strong> <code>{d.stable_id || 'Not available'}</code> (informational only)</p>
              <p><strong>WWID:</strong> <code>{d.wwid || 'Not available'}</code> · <strong>Serial:</strong> <code>{d.serial || 'Not available'}</code></p>
              <p><strong>SMART source:</strong> {d.smart.reason}; health is not a substitute for backup verification.</p>
              <p><strong>Whole-disk filesystem:</strong> {d.filesystem} {d.filesystem_uuid ? `· UUID ${d.filesystem_uuid}` : '· UUID unavailable'}</p>
              <p><strong>Mounts:</strong> {d.mountpoints.length ? d.mountpoints.join(', ') : d.mount_status==='unknown'?'Unknown':'None observed in this namespace'}</p>
              {d.partitions.length===0?<p>No partition nodes observed; this does not prove the disk is blank.</p>:
                <ul>{d.partitions.map(p=><li key={p.name}><strong>{p.name}</strong> · {size(p.size_bytes)} · {p.filesystem}
                  {p.filesystem_uuid && <> · UUID <code>{p.filesystem_uuid}</code></>}
                  {' · '}{p.mountpoints.length ? p.mountpoints.join(', ') : p.mount_status==='unknown'?'Mount state unknown':'Not mounted in this namespace'}</li>)}</ul>}
            </div>
          </details>
        </article>)}
        {observed && observed.length>0 && filteredDisks.length===0 && <p className="disk-empty-state" role="status">No disks match “{diskFilter}”. Clear the filter to show all disks.</p>}
      </div>
      {report?.status==='available' && report.disks.length===0 && <p className="small-muted">No supported physical-looking block disks were reported by the host.</p>}
      <p className="small-muted">Read and write rates are averages of completed host block-device I/O between observations, refreshed about every 30 seconds. They do not measure filesystem cache activity. A reported WWID or UUID can be missing, duplicated or stale. Inventory never approves a drive for formatting. The optional SMART probe runs outside Core and does not perform self-tests.</p>
    </Tile>
    <Tile>
      <div className="tile-title" id="backup-destination-preflight" tabIndex={-1}><span><Icon name="backup"/> Backup destination preflight</span><span className="tag">B011 · Read-only</span></div>
      <ErrorMessage message={targetError}/>
      <p className="small-muted">Checks existing Linux mounts under /mnt, /media and /srv. No disks are prepared, mounted, formatted or approved; repository and SMB sharing remain <strong>not configured</strong>. A candidate is only a suggestion to investigate.</p>
      {targets?.status==='incomplete' && <p className="small-muted">The OS root mount could not be identified. Results may be incomplete.</p>}
      {targets?.status==='available' && targets.mounts.length===0 && <p className="small-muted">No existing data mountpoints observed. Attach and mount a separate data drive before choosing a repository.</p>}
      <section className="backup-review" aria-label="Read-only backup destination review">
        <div className="backup-review-controls">
          <label htmlFor="backup-target-select">Review an existing mount
            <select id="backup-target-select" value={currentMount}
              onChange={event=>setSelectedMount(event.target.value)} disabled={!targets?.mounts.length}>
              <option value="">Choose a mounted location</option>
              {targets?.mounts.map((mount,index)=>
                <option key={mount.mountpoint+'-'+index} value={mount.mountpoint}>{mount.mountpoint}</option>)}
            </select>
          </label>
          <label htmlFor="backup-min-free">Required free space (GiB)
            <input id="backup-min-free" type="number" min="1" max="100000" step="1"
              value={minimumFreeGiB} onChange={event=>setMinimumFreeGiB(event.target.value)}
              inputMode="numeric"/>
          </label>
        </div>
        <div className="backup-review-result" aria-live="polite">
          <strong>{review.status==='no_selection'?'Choose a destination to review':
            review.status==='review_required'?'Manual review required · never approved':
            'Not recommended for backup use'}</strong>
          {review.status!=='no_selection' && <>
            <p className="small-muted">{review.observedAvailableBytes===null?'Capacity unavailable':
              size(review.observedAvailableBytes)+' observed free'} · {review.minimumFreeGiB===null?'Invalid free-space requirement':
              review.minimumFreeGiB+' GiB required'}</p>
            {review.warnings.length>0 &&
              <ul className="backup-review-warnings">{review.warnings.map(reason=>
                <li key={reason}>{reason.replaceAll('_',' ')}</li>)}</ul>}
          </>}
          <p className="small-muted">Read-only estimate from Core; no physical disk verification, backup approval,
            repository creation, SMB export or filesystem changes are possible here.</p>
        </div>
      </section>
      <div className="disk-list" aria-label="Observed backup target mountpoints">
        {targets?.mounts.map((mount,index)=><article className="disk-item" key={mount.mountpoint+'-'+index}>
          <div className="disk-heading">
            <div><strong><code>{mount.mountpoint}</code></strong><div className="small-muted">{mount.filesystem.toUpperCase()} · {mount.available_bytes===null?'Free space unverified':size(mount.available_bytes)+' free'}</div></div>
            <span className="disk-state">{mount.status==='candidate_unverified'?'Review required':'Not recommended'}</span>
          </div>
          <p className="small-muted">{mount.reasons.length?mount.reasons.map(reason=>reason.replaceAll('_',' ')).join(' · '):'No preflight warning observed; independent disk, ownership and write permissions still require verification.'}</p>
        </article>)}
      </div>
      <p className="small-muted">A passing capacity check does not prove the mount is an independent backup disk. SMB access and backup-job configuration require separate approved setup and real Windows/Linux access tests.</p>
    </Tile>
    <Tile>
      <div className="tile-title"><span><Icon name="storage"/> Private SMB sharing</span><span className="tag">B011 · Experimental</span></div>
      {smbError && <ErrorMessage message={smbError}/>}
      <p><strong>Service state:</strong> <span>{smb?.status==='active'?'Running — access not independently verified':
        smb?.status==='inactive'?'Inactive': 'Unavailable / unverified'}</span></p>
      <p className="small-muted">Opt-in isolated Samba, restricted to an explicitly selected private LAN address. Guest login is disabled by the proposed policy. This console cannot install, start, stop or edit shares: root-only CLI and separate approval are required.</p>
      <p className="small-muted">Share configuration, filesystem ACLs, firewall isolation, Windows/Linux access and restores are <strong>not verified by this service-status indicator</strong>.</p>
      <details className="disk-details"><summary>Operator setup and recovery commands</summary>
        <div className="disk-detail-content">
          <p>1. Verify a separate physical disk and mount, then inspect with <code>nexus-backup-targets --json</code>.</p>
          <p>2. Stage a private share using <code>nexus-smb-plan</code> and <code>nexus-smb-stage</code>.</p>
          <p>3. Use <code>sudo nexus-smbctl prepare</code> to validate an isolated SMB3 config, then <code>sudo nexus-smbaccess</code> for a dedicated user and ACL.</p>
          <p>4. Start explicitly using <code>sudo nexus-smbctl activate --confirm "ENABLE NEXUS SMB ON PRIVATE LAN"</code>. Stop with <code>sudo nexus-smbctl disable --confirm "DISABLE NEXUS SMB"</code>.</p>
          <p>5. Complete the real Windows/Linux guest-denial and write-permission tests before using the share for any backups.</p>
        </div>
      </details>
    </Tile>
    <Tile><div className="tile-title"><span><Icon name="shield"/> Drive Extender & Guardian</span><span className="tag">B022–B031 · staged delivery</span></div>
      <p><strong>Priority 1 · Storage:</strong> local ext4/XFS preparation and a mergerfs setup command are available for reviewed terminal use. Pooling uses already-mounted persistent data volumes and remains unverified; filesystem import, mount management, ZFS and block-level JBOD are not implemented.</p><p className="small-muted"><strong>Priority 2 · Docker:</strong> optional Docker/Compose app management. <strong>Priority 3 · Virtual machines:</strong> optional KVM/libvirt guest management.</p></Tile>
  </div>;
}

function shellQuote(value:string):string { return "'"+value.replaceAll("'","'\\''")+"'"; }
function SharedFoldersPage({smb,error,targets,targetsError,onOpenStorage,owner,csrf}:{smb:SmbServiceStatus|null;error:string|null;targets:BackupTargets|null;targetsError:string|null;onOpenStorage:()=>void;owner:boolean;csrf:string}) {
  const [selectedMount,setSelectedMount]=useState('');
  const [share,setShare]=useState('PrivateBackups');
  const [username,setUsername]=useState('backupuser');
  const [minimumFreeGiB,setMinimumFreeGiB]=useState('100');
  const [command,setCommand]=useState('');
  const [copyMessage,setCopyMessage]=useState('');
  const [stageCommand,setStageCommand]=useState('');
  const [stageCopyMessage,setStageCopyMessage]=useState('');
  const [discardCommand,setDiscardCommand]=useState('');
  const [discardCopyMessage,setDiscardCopyMessage]=useState('');
  const [management,setManagement]=useState<SmbManagementStatus|null>(null);
  const [managementError,setManagementError]=useState<string|null>(null);
  const [managementJob,setManagementJob]=useState<SetupJob|null>(null);
  const [managementAction,setManagementAction]=useState<Extract<SetupAction,'smb-enable'|'smb-disable'>|null>(null);
  const [managementSaving,setManagementSaving]=useState(false);
  const [managementNotice,setManagementNotice]=useState('');
  const loadManagement=useCallback(async()=>{
    if(!owner){setManagement(null);setManagementJob(null);return;}
    try{
      const report=await api.setupStatus();
      const next=report.applications?.smb;
      if(next?.source!=='nexus_smb_runtime'||next.data_simulated!==false)throw new Error('invalid_smb_status');
      setManagement(next);setManagementJob(report.progress?.job??null);setManagementError(null);
    }catch(e){setManagement(null);setManagementError(e instanceof ApiError?`SMB management status unavailable (${e.code}).`:'SMB management status unavailable.');}
  },[owner]);
  useEffect(()=>{void loadManagement();},[loadManagement]);
  useEffect(()=>{
    if(managementJob?.state!=='running')return;
    const timer=window.setInterval(()=>void loadManagement(),1800);
    return()=>window.clearInterval(timer);
  },[managementJob?.state,loadManagement]);
  const currentMount=targets?.mounts.some(m=>m.mountpoint===selectedMount)?selectedMount:'';
  const review=reviewObservedTarget(targets,currentMount,minimumFreeGiB);
  const reservedShares=new Set(['global','homes','printers','print$','ipc$','admin$']);
  const reservedUsers=new Set(['root','nobody','guest','daemon','bin','sys','lp','www-data']);
  const shareValid=/^[A-Za-z][A-Za-z0-9_-]{2,31}$/.test(share)&&!reservedShares.has(share.toLowerCase());
  const userValid=/^[a-z][a-z0-9_-]{2,31}$/.test(username)&&!reservedUsers.has(username);
  const commandReady=review.status==='review_required'&&shareValid&&userValid&&review.minimumFreeGiB!==null;
  const staged=smb?.staged_previews;
  const stagedLabel=staged?.status==='empty'?'None observed':staged?.status==='present'?`${staged.count} inactive preview${staged.count===1?'':'s'}`:staged?.status==='unsafe'?'Unsafe state':'Unavailable';
  function createCommand(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!commandReady)return;
    setCommand(`nexus-smb-plan --target ${shellQuote(currentMount)} --share ${shellQuote(share)} --user ${shellQuote(username)} --minimum-free-gib ${review.minimumFreeGiB} --json`);
    setCopyMessage('');
    setStageCommand('');
    setStageCopyMessage('');
  }
  function resetGeneratedCommands(){
    setCommand('');setCopyMessage('');setStageCommand('');setStageCopyMessage('');
  }
  function createStageCommand(){
    if(!command||!commandReady)return;
    const confirmation=`STAGE ${share} OFFLINE`;
    setStageCommand(`sudo nexus-smb-stage stage --target ${shellQuote(currentMount)} --share ${shellQuote(share)} --user ${shellQuote(username)} --minimum-free-gib ${review.minimumFreeGiB} --confirm ${shellQuote(confirmation)}`);
    setStageCopyMessage('');
  }
  async function copyCommand(){
    if(!command)return;
    try { await navigator.clipboard.writeText(command);setCopyMessage('Command copied. It has not been run.'); }
    catch { setCopyMessage('Clipboard access is unavailable. Select and copy the command below.'); }
  }
  async function copyStageCommand(){
    if(!stageCommand)return;
    try { await navigator.clipboard.writeText(stageCommand);setStageCopyMessage('Command copied. It has not been run.'); }
    catch { setStageCopyMessage('Clipboard access is unavailable. Select and copy the command below.'); }
  }
  function createDiscardCommand(name:string){
    const confirmation=`DISCARD ${name} PREVIEW`;
    setDiscardCommand(`sudo nexus-smb-stage discard --share ${shellQuote(name)} --confirm ${shellQuote(confirmation)}`);
    setDiscardCopyMessage('');
  }
  async function copyDiscardCommand(){
    if(!discardCommand)return;
    try { await navigator.clipboard.writeText(discardCommand);setDiscardCopyMessage('Command copied. It has not been run.'); }
    catch { setDiscardCopyMessage('Clipboard access is unavailable. Select and copy the command below.'); }
  }
  const selectedActionInfo=managementAction==='smb-enable'
    ?{label:'Enable SMB sharing',confirmation:'ENABLE NEXUS SMB ON PRIVATE LAN',description:'Nexus will recheck the prepared share configuration, mounted disk identity, dedicated account, ACL, Samba policy and selected private LAN listener before enabling the service. It does not change firewall rules. Windows/Linux access and backup restore remain unverified.'}
    :managementAction==='smb-disable'
      ?{label:'Disable SMB sharing',confirmation:'DISABLE NEXUS SMB',description:'Stop and disable only the Nexus-managed SMB service and its guard timer. Share files, configuration and accounts are kept.'}
      :null;
  const smbActive=management?.active===true||(management?.active!==false&&smb?.status==='active');
  const smbInactive=management?.active===false||(management?.active!==true&&smb?.status==='inactive');
  const managementBusy=managementJob?.state==='running';
  function chooseManagementAction(next:Extract<SetupAction,'smb-enable'|'smb-disable'>){
    setManagementAction(next);setManagementNotice('');setManagementError(null);
  }
  async function submitManagementAction(){
    if(!owner||!managementAction||!selectedActionInfo||managementSaving||managementBusy)return;
    setManagementSaving(true);setManagementError(null);setManagementNotice('');
    try{
      const result=await api.setupAction(csrf,managementAction,{},'',selectedActionInfo.confirmation);
      setManagementJob(result.job);setManagementAction(null);
      setManagementNotice('Request accepted. Nexus is checking the resulting SMB service state.');
    }catch(e){setManagementError(e instanceof ApiError?`SMB action could not be started (${e.code}).`:'SMB action could not be started.');}
    finally{setManagementSaving(false);}
  }
  const serviceLabel=smbActive?'Running':management?.active===false||smb?.status==='inactive'?'Inactive':'Unavailable';
  return <div className="content-stack smb-page">
    <div className="section-top"><div><span className="eyebrow">STORAGE / B011</span><h2>Shared folders</h2><p className="small-muted">Review an observed mount and prepare a read-only SMB plan.</p></div><span className="tag">Experimental · operator controlled</span></div>
    <ErrorMessage message={error}/>
    <div className="smb-summary-grid">
      <Tile className="smb-service-card"><div className="tile-title"><span><Icon name="network"/> Nexus SMB service</span><span className="tag">{owner?'Owner controls':'Read-only status'}</span></div>
        <div className="smb-service-state"><span className={'smb-state-mark '+(smbActive?'active':smbInactive?'inactive':'unknown')}/><strong>{serviceLabel}</strong></div>
        <div className="smb-stage-status" aria-live="polite"><div><small>Inactive staged previews</small><strong>{stagedLabel}</strong></div>{staged?.status==='present'&&<div className="smb-stage-names" aria-label="Observed staged share names">{staged.shares.map(name=><div className="smb-stage-name" key={name}><span className="tag">{name}</span><button type="button" className="btn btn-subtle btn-small" onClick={()=>createDiscardCommand(name)}>Prepare cleanup command</button></div>)}</div>}<p className="small-muted">{staged?.note||'Staged preview status is unavailable.'} Names only: preview contents remain root-only and are not checked or activated.</p></div>
        {discardCommand&&staged?.status==='present'&&<div className="smb-command smb-discard-command"><div><strong>Local preview cleanup</strong><button type="button" className="btn btn-subtle btn-small" onClick={()=>void copyDiscardCommand()}>Copy command</button></div><pre><code>{discardCommand}</code></pre><p className="small-muted">This command has not been run. It removes only the inactive preview file, not target data or a live Samba share. It requires local sudo.</p><p role="status" className="small-muted">{discardCopyMessage}</p></div>}
        <div className="smb-facts"><div><small>Enabled at boot</small><strong>{smb?.enabled===true?'Yes':smb?.enabled===false?'No':'Unavailable'}</strong></div><div><small>Configured shares</small><strong>{management?.configured===true?management.shares.length:'Unverified'}</strong></div><div><small>Client access</small><strong>Not tested</strong></div><div><small>Firewall</small><strong>Not verified</strong></div></div>
        {owner&&management?.configured===true&&management.shares.length>0&&<p className="small-muted">Prepared share names: <code>{management.shares.join(', ')}</code></p>}
        {owner&&managementError&&<ErrorMessage message={managementError}/>}
        {owner&&managementNotice&&<p role="status" className="small-muted">{managementNotice}</p>}
        {owner&&<div className="smb-controls">
          {management?.available&&management.configured===true&&!smbActive&&<button type="button" className="btn btn-primary" disabled={managementBusy} onClick={()=>chooseManagementAction('smb-enable')}>Enable SMB sharing</button>}
          {smbActive&&<button type="button" className="btn btn-danger" disabled={managementBusy} onClick={()=>chooseManagementAction('smb-disable')}>Disable SMB sharing</button>}
          <button type="button" className="btn btn-subtle btn-small" disabled={managementBusy} onClick={()=>void loadManagement()}>{managementBusy?'Checking…':'Refresh SMB status'}</button>
        </div>}
        {owner&&selectedActionInfo&&<div className="smb-command smb-confirm-action"><div><strong>Confirm {selectedActionInfo.label}</strong><button type="button" className="btn btn-subtle btn-small" onClick={()=>{setManagementAction(null);}}>Cancel</button></div><p className="small-muted">{selectedActionInfo.description}</p><div className="field-form"><p className="small-muted">Authorised by your current owner session.</p><button type="button" className={managementAction==='smb-disable'?'btn btn-danger':'btn btn-primary'} disabled={managementSaving||managementBusy} onClick={()=>void submitManagementAction()}>{managementSaving?'Submitting…':selectedActionInfo.label}</button></div></div>}
        {owner&&management?.configured!==true&&<p className="small-muted">After preparing a share and its dedicated account/ACL with the local administrator commands below, the owner can enable it here. Nexus never creates accounts or changes share permissions from the browser.</p>}
        <p className="small-muted">A configured share is not proof of Windows/Linux access or a successful backup/restore. Nexus does not install Samba or change firewall rules.</p>
      </Tile>
      <Tile className="smb-storage-card"><div className="tile-title"><span><Icon name="storage"/> Observed storage targets</span><button type="button" className="overview-link" onClick={onOpenStorage}>Drive Extender <Icon name="arrow" size={14}/></button></div>
        {targetsError&&<ErrorMessage message={targetsError}/>}
        {targets?.status==='incomplete'&&<p className="small-muted">Mount observations are incomplete because the OS root mount could not be identified.</p>}
        {targets?.status==='available'&&targets.mounts.length===0&&<p className="small-muted">No existing mount under <code>/mnt</code>, <code>/media</code>, or <code>/srv</code> is available to review.</p>}
        {targets?.mounts.length ? <div className="smb-target-list">{targets.mounts.map((mount,index)=><button type="button" key={mount.mountpoint+'-'+index} className={'smb-target '+(currentMount===mount.mountpoint?'selected':'')} onClick={()=>{setSelectedMount(mount.mountpoint);resetGeneratedCommands();}}><span><strong>{mount.mountpoint}</strong><small>{mount.filesystem.toUpperCase()} · {mount.available_bytes===null?'Free space unavailable':`${(mount.available_bytes/1e9).toFixed(1)} GB free`}</small></span><span className="tag">{mount.status==='candidate_unverified'?'Review required':'Not recommended'}</span></button>)}</div> : !targets && !targetsError ? <p className="small-muted">Waiting for a live mount observation.</p> : null}
        <p className="small-muted">These are candidates from the Nexus Core process namespace. A mount, device name, capacity reading, or reported identifier does not prove a separate physical backup disk.</p>
      </Tile>
    </div>
    <Tile className="smb-plan-card"><div className="tile-title"><span><Icon name="sparkles"/> Build a dry-run plan</span><span className="tag">No changes made</span></div>
      <p className="small-muted">This form uses the live, read-only mount inventory. It creates a command for <code>nexus-smb-plan</code>, which performs its own current host checks and prints a proposal. The planner is read-only and proposes named-user access with guests disabled.</p>
      <form className="smb-plan-form" onSubmit={createCommand}>
        <label htmlFor="smb-mount">Observed mount<select id="smb-mount" value={currentMount} onChange={event=>{setSelectedMount(event.target.value);resetGeneratedCommands();}} disabled={!targets?.mounts.length}><option value="">Choose a mounted location</option>{targets?.mounts.map((mount,index)=><option key={mount.mountpoint+'-'+index} value={mount.mountpoint}>{mount.mountpoint} · {mount.filesystem}</option>)}</select></label>
        <label htmlFor="smb-share">Proposed share name<input id="smb-share" value={share} maxLength={32} autoComplete="off" onChange={event=>{setShare(event.target.value);resetGeneratedCommands();}} aria-invalid={!shareValid}/><small>{shareValid?'3–32 ASCII letters, numbers, underscore or hyphen.':'Use 3–32 safe characters; reserved Samba names are unavailable.'}</small></label>
        <label htmlFor="smb-user">Dedicated Samba user<input id="smb-user" value={username} maxLength={32} autoComplete="off" onChange={event=>{setUsername(event.target.value);resetGeneratedCommands();}} aria-invalid={!userValid}/><small>{userValid?'Lowercase letters, numbers, underscore or hyphen.':'Use 3–32 lowercase safe characters; reserved names are unavailable.'}</small></label>
        <label htmlFor="smb-minimum">Minimum free space (GiB)<input id="smb-minimum" type="number" min="1" max="100000" step="1" value={minimumFreeGiB} inputMode="numeric" onChange={event=>{setMinimumFreeGiB(event.target.value);resetGeneratedCommands();}}/></label>
        <button type="submit" className="btn btn-primary" disabled={!commandReady}>Generate read-only plan command <Icon name="arrow" size={16}/></button>
      </form>
      <div className="smb-plan-result" aria-live="polite"><strong>{!currentMount?'Choose a mount to review':review.status==='review_required'?'Manual review still required': 'This target is not recommended for planning'}</strong>
        {currentMount&&<><p className="small-muted">{review.observedAvailableBytes===null?'Free capacity is unavailable':`${(review.observedAvailableBytes/1e9).toFixed(1)} GB observed free`} · {review.minimumFreeGiB===null?'Set a valid minimum':`${review.minimumFreeGiB} GiB required`}</p>{review.warnings.length>0&&<ul>{review.warnings.map(reason=><li key={reason}>{reason.replaceAll('_',' ')}</li>)}</ul>}</>}
        <p className="small-muted">This browser review is advisory. The server CLI repeats the checks. It does not verify independent disk identity, approve backup use, stage a share, create a user, grant ACLs, or change Samba.</p>
      </div>
      {command&&commandReady&&<div className="smb-command"><div><strong>Read-only command</strong><button type="button" className="btn btn-subtle btn-small" onClick={()=>void copyCommand()}>Copy command</button></div><pre><code>{command}</code></pre><p role="status" className="small-muted">{copyMessage||'This command has not been run.'}</p></div>}
      {command&&commandReady&&<div className="smb-stage-next"><div><strong>Next: stage an inactive preview</strong><span className="tag">Requires local sudo</span></div><p className="small-muted">Run the read-only plan on the server and review its output first. Then generate a separate staging command. The CLI repeats its host checks and writes only a root-owned JSON preview; it does not load a Samba configuration or start a share.</p><button type="button" className="btn btn-subtle btn-small" onClick={createStageCommand}>Show offline staging command</button></div>}
      {stageCommand&&commandReady&&<div className="smb-command smb-stage-command"><div><strong>Offline staging command</strong><button type="button" className="btn btn-subtle btn-small" onClick={()=>void copyStageCommand()}>Copy command</button></div><pre><code>{stageCommand}</code></pre><p className="small-muted">This command has not been run. If you run it, it creates an inactive, root-only preview and does not create an account, grant an ACL, or expose SMB.</p><p role="status" className="small-muted">{stageCopyMessage}</p></div>}
    </Tile>
    <Tile><div className="tile-title"><span><Icon name="backup"/> Operator steps after planning</span><span className="tag">Local administrator setup</span></div><div className="smb-steps"><div><b>1</b><span><strong>Verify the disk and mount</strong><small>Confirm independent physical storage and ownership outside Nexus.</small></span></div><div><b>2</b><span><strong>Stage and prepare offline</strong><small>Use the CLI to stage the proposal, then validate an isolated SMB3 configuration.</small></span></div><div><b>3</b><span><strong>Review access and network rules</strong><small>Create a dedicated account and scoped ACL; check LAN-only firewall rules manually.</small></span></div><div><b>4</b><span><strong>Activate only after review</strong><small>Enable the locally prepared share here after owner reauthentication, or use the fixed local CLI command.</small></span></div><div><b>5</b><span><strong>Test from real clients</strong><small>Verify guest denial, read/write permissions, reboot and disk removal before using backups.</small></span></div></div>
      <details className="disk-details"><summary>Operator setup and recovery commands</summary><div className="disk-detail-content">
        <p>Plan: <code>nexus-smb-plan --target /srv/backup-drive --share PrivateBackups --user backupuser --minimum-free-gib 100 --json</code></p>
        <p>Stage: <code>sudo nexus-smb-stage stage --target /srv/backup-drive --share PrivateBackups --user backupuser --confirm 'STAGE PrivateBackups OFFLINE'</code></p>
        <p>Prepare an inactive configuration: <code>sudo nexus-smbctl prepare --share PrivateBackups --interface enp1s0 --bind 192.168.100.25 --access read-only --confirm 'PREPARE PrivateBackups RO'</code></p>
        <p>To stop access: <code>sudo nexus-smbctl disable --confirm 'DISABLE NEXUS SMB'</code></p>
        <p>Review the full <a href="https://github.com/edworthy/nexus/blob/main/docs/B011_SMB_MANAGEMENT.md">SMB operator guide</a> and perform the real-client acceptance checks before using the share for backups.</p>
      </div></details>
    </Tile>
  </div>;
}

function OverviewStorage({report,error,onOpen}:{report:DiskInventory|null;error:string|null;onOpen:()=>void}) {
  const available=report?.source==='linux_sysfs_read_only' && report.scope==='nexus_host_block_devices_only' &&
    report.data_simulated===false && report.status==='available' && Array.isArray(report.disks);
  const disks=available ? report.disks : [];
  return <Tile className="overview-storage"><div className="tile-title"><span><Icon name="storage"/> Server storage</span><button type="button" className="overview-link" onClick={onOpen}>View drives <Icon name="arrow" size={14}/></button></div>
    {!available ? <p className="small-muted">{error || 'Disk inventory is unavailable.'}</p> : disks.length===0 ? <p className="small-muted">No supported disks observed.</p> : <>
      <div className="overview-storage-count"><strong>{disks.length}{report.inventory_truncated?'+':''}</strong><span>disks displayed</span></div>
      <div className="overview-drive-list">{disks.slice(0,4).map(d=><div className="overview-drive-row" key={d.name}><div><strong>{d.model || d.name}</strong><small>{d.name} · {sizeText(d.capacity_bytes)}</small></div><span>{d.smart.status==='standby'?'Sleeping':d.smart.status!=='available'?'SMART unavailable':d.smart.health==='passed'?'SMART passed':d.smart.health==='failed'?'SMART failed':'SMART unverified'}</span></div>)}</div>
      {disks.length>4 && <p className="small-muted">{disks.length-4} more displayed in Drive Extender.</p>}
      {report.inventory_truncated && <p className="small-muted">Inventory is incomplete.</p>}
    </>}
  </Tile>;
}
function Overview({ modules, checked, error, telemetry, telemetryError, network, networkError, history, period, onPeriod, disks, diskError, owner, onDownload, onNavigate }:
 { modules: Capability[] | null; checked: Date | null; error: string | null; telemetry: HostTelemetry | null;
   telemetryError: string | null; network:NetworkLive|null; networkError:string|null; history:NetworkHistory|null;
   period:'24h'|'7d'; onPeriod:(p:'24h'|'7d')=>void; disks:DiskInventory|null; diskError:string|null;
   owner: boolean; onDownload: () => void; onNavigate: (p: Page)=>void }) {
  const get = (id: string) => modules?.find(x=>x.id===id);
  const highlights: { id: string; icon: IconName; title: string; page: Page }[] = [
    { id: 'storage', icon: 'storage', title: 'Server storage', page: 'storage' },
    { id: 'backup', icon: 'backup', title: 'Computer backups', page: 'backups' },
    { id: 'recovery', icon: 'recovery', title: 'Recovery', page: 'recovery' },
    { id: 'core', icon: 'server', title: 'Nexus Core', page: 'overview' }
  ];
  return <div className="content-stack overview-content"><ErrorMessage message={error}/>
    <HostSnapshot metrics={telemetry} message={telemetryError} network={network} networkError={networkError} modules={modules} owner={owner} onDownload={onDownload}>
    <div className="overview-dashboard-grid"><div className="overview-column"><OverviewStorage report={disks} error={diskError} onOpen={()=>onNavigate('storage')}/>
      <Tile className="overview-backups"><div className="tile-title"><span><Icon name="backup"/> Computers &amp; backup</span><button type="button" className="overview-link" onClick={()=>onNavigate('backups')}>View all computers <Icon name="arrow" size={14}/></button></div><div className="overview-table-head"><span>Computer</span><span>Last backup</span><span>Protection</span></div><div className="overview-placeholder">Individual computer backup data is not connected.</div><Status cap={get('backup')}/></Tile>
    </div><div className="overview-column overview-main-column"><Tile className="overview-history"><div className="tile-title"><span><Icon name="network"/> Historic network traffic</span><div className="net-periods" role="group" aria-label="History timeframe"><button type="button" aria-pressed={period==='24h'} onClick={()=>onPeriod('24h')}>24 hours</button><button type="button" aria-pressed={period==='7d'} onClick={()=>onPeriod('7d')}>7 days</button></div></div><HistoryBars history={history?.period===period?history:null}/><p className="small-muted">Physical host interfaces only. Gaps mean not measured.</p></Tile>
      <Tile className="overview-breakdown"><div className="tile-title"><span><Icon name="network"/> Web traffic breakdown</span><button type="button" className="overview-link" onClick={()=>onNavigate('network')}>Collection scope <Icon name="arrow" size={14}/></button></div><div className="overview-breakdown-grid"><div><strong>Top sources</strong><p>Not connected</p></div><div><strong>Top destinations</strong><p>Not connected</p></div></div><p className="small-muted">No client attribution or destination URLs are available from host counters.</p></Tile>
    </div><div className="overview-column"><Tile className="overview-platform"><div className="tile-title"><span><Icon name="shield"/> Network health</span><button type="button" className="overview-link" onClick={()=>onNavigate('network')}>View network <Icon name="arrow" size={14}/></button></div><div className="overview-health-summary"><Icon name="network" size={25}/><div><strong>{networkAvailable(network)?'Host network counters':'Network counters unavailable'}</strong><small>{networkAvailable(network)?'Host interfaces observed; connection health is not verified.':'No verified host network sample.'}</small></div></div><div className="overview-status-list">{highlights.map(item=><button type="button" key={item.id} className="overview-status-row" onClick={()=>onNavigate(item.page)}><span><Icon name={item.icon} size={15}/>{item.title}</span><Status cap={get(item.id)}/></button>)}</div><p className="small-muted">Last checked {timeLabel(checked)}</p></Tile>
      <Tile><div className="tile-title"><span><Icon name="app"/> Components</span><button type="button" className="overview-link" onClick={()=>onNavigate('components')}>Open component status <Icon name="arrow" size={14}/></button></div><p className="small-muted">Check Nexus, Docker, OwnTone, UrBackup, SMB and QEMU/libvirt installation and service state in one place.</p><Status cap={get('applications')}/></Tile>
      <Tile><div className="tile-title"><span><Icon name="clock"/> Recent activity</span></div><p className="small-muted">No server activity feed is connected on this page.</p></Tile></div></div>
    </HostSnapshot>
    <Tile><div className="tile-title"><span><Icon name="grid"/> All Nexus capabilities</span><span className="tag">From Core API</span></div><div className="capability-rows">{modules?.length ? modules.map(cap=><div className="capability-row" key={cap.id}><div><strong>{cap.name}</strong><small>{cap.description}</small></div><Status cap={cap}/></div>) : <div className="empty-state">No verified Core capabilities available. Check the local service and refresh.</div>}</div></Tile>
  </div>;
}

function UserAdmin({ me }: { me: Me }) {
  const [users,setUsers]=useState<UserRecord[]|null>(null);
  const [events,setEvents]=useState<ActivityRecord[]|null>(null);
  const [error,setError]=useState<string|null>(null);
  const [working,setWorking]=useState(false);
  const [newName,setNewName]=useState('');
  const [newPassword,setNewPassword]=useState('');
  const [confirmName,setConfirmName]=useState<string|null>(null);
  const reload=useCallback(async()=>{
    try {const [u,e] = await Promise.all([api.users(),api.events()]);setUsers(u.users);setEvents(e.events);setError(null);}
    catch {setError('Account data is unavailable. No changes were made.');setUsers(null);setEvents(null);}
  },[]);
  useEffect(()=>{if(me.role==='owner')void reload();},[me.role,reload]);
  if(me.role!=='owner')return <Tile><h2>Access restricted</h2><p>Only Nexus owners can manage accounts. Your viewer access is read-only.</p></Tile>;
  async function create(e:FormEvent<HTMLFormElement>){e.preventDefault();setWorking(true);setError(null);try {await api.createViewer(me.csrf,newName,newPassword);setNewName('');setNewPassword('');await reload();} catch {setError('Could not create the viewer. Check the username, password strength or duplicate accounts.');}finally{setWorking(false);}}
  async function revoke(name:string){setWorking(true);setError(null);try {await api.revokeViewer(me.csrf,name);setConfirmName(null);await reload();}catch{setError('The viewer could not be revoked.');}finally{setWorking(false);}}
  return <div className="content-stack"><ErrorMessage message={error}/><div className="lower-grid"><Tile><div className="tile-title"><span><Icon name="users"/> User accounts</span><span className="tag">Owner only</span></div><div className="account-list">{users?.map(user=><div className="account-row" key={user.username}><span className="account-avatar">{user.username.charAt(0).toUpperCase()}</span><span className="account-name"><strong>{user.username}</strong><small>{user.role}</small></span>{user.role==='viewer' && <>{confirmName===user.username?<span className="confirmation"><button className="btn btn-danger btn-small" onClick={()=>void revoke(user.username)} disabled={working}>Confirm revoke</button><button className="btn btn-subtle btn-small" onClick={()=>setConfirmName(null)}>Cancel</button></span>:<button className="btn btn-subtle btn-small" onClick={()=>setConfirmName(user.username)}>Revoke</button>}</>}</div>)}{!users && <p className="small-muted">Loading account list…</p>}</div></Tile>
    <Tile><div className="tile-title"><span><Icon name="users"/> Add a viewer</span><span className="tag">Read-only access</span></div><form className="field-form" onSubmit={create}><label htmlFor="new-user">Username</label><input id="new-user" required autoComplete="off" minLength={3} maxLength={32} value={newName} onChange={e=>setNewName(e.target.value)} placeholder="e.g. family"/><label htmlFor="new-password">Temporary password</label><input id="new-password" type="password" minLength={14} required autoComplete="new-password" value={newPassword} onChange={e=>setNewPassword(e.target.value)}/><p className="small-muted">Viewers can inspect available module status but cannot change system settings.</p><button className="btn btn-primary" disabled={working}>Create viewer</button></form></Tile></div>
    <Tile><div className="tile-title"><span><Icon name="clock"/> Account activity</span><span className="tag">Local history · not immutable</span></div><div className="activity-list">{events?.length ? events.map((event,i)=><div className="activity-row" key={`${event.timestamp}-${i}`}><span className="activity-icon"><Icon name="shield" size={16}/></span><div><strong>{event.action.replaceAll('_',' ')}</strong><small>{event.actor} · {event.subject}</small></div><time>{new Date(event.timestamp*1000).toLocaleString('en-GB')}</time></div>) : <p className="small-muted">No account events available.</p>}</div></Tile></div>;
}
function Account({ me, onSignedOut }: { me:Me;onSignedOut:()=>void }) {
  const [current,setCurrent]=useState('');const [next,setNext]=useState('');const [working,setWorking]=useState(false);const [message,setMessage]=useState<string|null>(null);
  async function submit(e:FormEvent<HTMLFormElement>){e.preventDefault();setWorking(true);setMessage(null);try{await api.password(me.csrf,current,next);setCurrent('');setNext('');onSignedOut();}catch{setMessage('Password update denied. Verify your current password and the minimum length.');}finally{setWorking(false);}}
  return <div className="content-stack"><Tile><div className="tile-title"><span><Icon name="shield"/> Your local account</span><Status cap={{id:'local',name:'Local account',state:'ready_local_api',description:'Authenticated account',actions_enabled:false,data_verified:true}}/></div><div className="settings-grid"><div><small>Signed in as</small><strong>{me.username}</strong></div><div><small>Role</small><strong>{me.role}</strong></div><div><small>Session expires</small><strong>{new Date(me.expires*1000).toLocaleString('en-GB')}</strong></div></div></Tile><Tile><div className="tile-title"><span><Icon name="lock"/> Change password</span></div><form className="field-form narrow-form" onSubmit={submit}><label htmlFor="current-password">Current password</label><input id="current-password" type="password" autoComplete="current-password" required value={current} onChange={e=>setCurrent(e.target.value)}/><label htmlFor="next-password">New password · 14 characters minimum</label><input id="next-password" type="password" minLength={14} autoComplete="new-password" required value={next} onChange={e=>setNext(e.target.value)}/><ErrorMessage message={message}/><button className="btn btn-primary" disabled={working}>Update password & sign out</button></form></Tile><Tile><div className="tile-title"><span><Icon name="lock"/> Local security boundaries</span></div><p className="small-muted">This pre-alpha uses a self-signed certificate and operates on your server's loopback interface. Only the owner-authorised Server setup page exposes narrowly scoped configuration actions. The first-run launcher defaults to private LAN HTTPS; multi-factor authentication is not enabled.</p></Tile>{me.role==='owner'&&<Tile><div className="tile-title"><span><Icon name="vm"/> Remote access</span></div><RemoteDesktopGuide/></Tile>}</div>;
}

function validBackupTargets(report:BackupTargets):boolean {
  if(report?.api_version!=='v1'||report.source!=='linux_mountinfo_statvfs_read_only'||
     report.scope!=='nexus_host_local_mounts'||report.data_simulated!==false||
     report.privileged_actions!==false||report.repository_status!=='not_configured'||
     report.smb_status!=='not_configured'||!['available','incomplete'].includes(report.status)||
     !Array.isArray(report.mounts)||report.mounts.length>128||!Number.isSafeInteger(report.candidate_count)||
     report.candidate_count<0||typeof report.note!=='string')return false;
  return report.mounts.every(mount=>{
    const bytes=(value:number|null)=>value===null||(Number.isSafeInteger(value)&&value>=0);
    return !!mount&&typeof mount.mountpoint==='string'&&mount.mountpoint.length<=255&&
      typeof mount.filesystem==='string'&&typeof mount.device==='string'&&
      bytes(mount.capacity_bytes)&&bytes(mount.available_bytes)&&
      (mount.capacity_bytes===null||mount.available_bytes===null||mount.available_bytes<=mount.capacity_bytes)&&
      (mount.status==='candidate_unverified'||mount.status==='not_recommended')&&
      Array.isArray(mount.reasons)&&mount.reasons.every(reason=>typeof reason==='string')&&
      mount.mount_scope==='nexus_core_process_namespace'&&
      mount.eligible_for_automated_backup===false&&mount.operator_must_verify_independent_disk===true;
  });
}

export default function App(){
  const [phase,setPhase]=useState<'loading'|'setup'|'login'|'ready'|'offline'>('loading');
  const [startupError,setStartupError]=useState('The local authentication gateway cannot be reached.');
  const [session,setSession]=useState<Me|null>(null);
  const [page,setPage]=useState<Page>(()=>window.location.hash==='#components'?'components':'overview');
  useEffect(()=>{
    const hash=window.location.hash;
    if(page==='components'&&hash!=='#components')window.history.replaceState(null,'',window.location.pathname+'#components');
    else if(page!=='components'&&hash==='#components')window.history.replaceState(null,'',window.location.pathname);
  },[page]);
  const [dark,setDark]=useState(true);
  const [modules,setModules]=useState<Capability[]|null>(null);
  const [telemetry,setTelemetry]=useState<HostTelemetry|null>(null);
  const [installedBuild,setInstalledBuild]=useState<InstalledBuild|null>(null);
  const liveRefresh=useRef<()=>void>(()=>{});
  const buildRefresh=useRef<()=>void>(()=>{});
  const [telemetryError,setTelemetryError]=useState<string|null>(null);
  const [network,setNetwork]=useState<NetworkLive|null>(null);
  const [disks,setDisks]=useState<DiskInventory|null>(null);
  const [disksError,setDisksError]=useState<string|null>(null);
  const [backupTargets,setBackupTargets]=useState<BackupTargets|null>(null);
  const [backupTargetsError,setBackupTargetsError]=useState<string|null>(null);
  const [smbStatus,setSmbStatus]=useState<SmbServiceStatus|null>(null);
  const [smbStatusError,setSmbStatusError]=useState<string|null>(null);
  const [history,setHistory]=useState<NetworkHistory|null>(null);
  const [networkError,setNetworkError]=useState<string|null>(null);
  const [networkPeriod,setNetworkPeriod]=useState<'24h'|'7d'>('24h');
  const [checked,setChecked]=useState<Date|null>(null);
  const [apiError,setApiError]=useState<string|null>(null);
  const [refreshing,setRefreshing]=useState(false);
  const initialize=useCallback(async()=>{
    try {const status=await api.status(); if(status.setup_required){setPhase('setup');return;}try{const me=await api.me();setSession(me);setPhase('ready');}catch(e){if(e instanceof ApiError && e.status===401){setPhase('login');return;}throw e;}}
    catch {setStartupError('The local HTTPS gateway is unavailable or its account database is not ready.');setPhase('offline');}
  },[]);
  useEffect(()=>{void initialize();},[initialize]);
  // Resume an unfinished checklist after a fresh login/reload. A missing
  // optional controller never blocks access to the existing dashboard.
  useEffect(()=>{
    if(phase!=='ready'||session?.role!=='owner')return;
    let cancelled=false;
    void api.setupStatus().then(report=>{
      if(!cancelled&&report.ok===true&&report.progress?.version===1&&report.progress.finished===false)
        setPage(current=>current==='overview'?'server-setup':current);
    }).catch(()=>{});
    return()=>{cancelled=true;};
  },[phase,session?.username,session?.role]);
  const refresh=useCallback(async()=>{
    setRefreshing(true);
    try {
      const [caps, net, historic, diskResult, targetResult, smbResult] = await Promise.allSettled([api.capabilities(), api.networkLive(), api.networkHistory(networkPeriod), api.disks(), api.backupTargets(), api.smbStatus()]);
      if (caps.status === 'fulfilled' && Array.isArray(caps.value.data)) {
        setModules(caps.value.data); setChecked(new Date()); setApiError(null);
      } else {
        setModules(null);setChecked(null);setApiError('Nexus Core is unavailable. No module status can be verified.');
      }
      if (net.status === 'fulfilled' && networkAvailable(net.value)) {
        setNetwork(net.value);setNetworkError(null);
      } else {setNetwork(null);setNetworkError('Network counters unavailable — no sample traffic shown.');}
      if (historic.status === 'fulfilled' && historic.value?.source === 'linux_proc_net_dev' &&
          historic.value.scope === 'nexus_host_interfaces_only' && historic.value.data_simulated === false) {
        setHistory(historic.value);
      } else {setHistory(null);}
      if (diskResult.status === 'fulfilled' && diskResult.value.source === 'linux_sysfs_read_only' && diskResult.value.data_simulated === false && Array.isArray(diskResult.value.disks)) {
        setDisks(diskResult.value);setDisksError(null);
      } else {setDisks(null);setDisksError('Disk inventory is unavailable; no device information is being inferred.');}
      if (targetResult.status === 'fulfilled' && validBackupTargets(targetResult.value)) {
        setBackupTargets(targetResult.value);setBackupTargetsError(null);
      } else {setBackupTargets(null);setBackupTargetsError('Backup destination preflight unavailable; no targets are being inferred.');}
      if (smbResult.status==='fulfilled' && smbResult.value?.source==='systemd_read_only' &&
          smbResult.value.privileged_actions === false && smbResult.value.firewall_verified === false &&
          smbResult.value.windows_linux_access_verified === false) {
        setSmbStatus(smbResult.value);setSmbStatusError(null);
      } else { setSmbStatus(null);setSmbStatusError('SMB service status unavailable; no configuration or safe access is being inferred.'); }
      if ((caps.status === 'rejected' && caps.reason instanceof ApiError && caps.reason.status === 401) ||
          (net.status === 'rejected' && net.reason instanceof ApiError && net.reason.status === 401) ||
          (historic.status === 'rejected' && historic.reason instanceof ApiError && historic.reason.status === 401) ||
          (diskResult.status === 'rejected' && diskResult.reason instanceof ApiError && diskResult.reason.status === 401) ||
          (targetResult.status === 'rejected' && targetResult.reason instanceof ApiError && targetResult.reason.status === 401) ||
          (smbResult.status === 'rejected' && smbResult.reason instanceof ApiError && smbResult.reason.status === 401)) {
        setSession(null);setPhase('login');setTelemetry(null);setModules(null);setNetwork(null);setHistory(null);setDisks(null);setBackupTargets(null);setSmbStatus(null);
      }
    } finally { setRefreshing(false); }
  },[networkPeriod]);
  const refreshAfterStorage=useCallback(()=>{void refresh();},[refresh]);
  useEffect(()=>{if(phase!=='ready')return;void refresh();const timer=window.setInterval(()=>void refresh(),30000);return()=>window.clearInterval(timer);},[phase,refresh]);
  // Fast host readings are independent of the slower disk/network history calls.
  useEffect(()=>{
    if(phase!=='ready'||page!=='overview'||!session){setTelemetry(null);return;}
    let alive=true,inFlight=false;
    async function read(){
      if(!alive||inFlight)return;
      inFlight=true;
      try{
        const sample=await api.metrics();
        if(!alive)return;
        if(sample?.source!=='linux_kernel_read_only'||sample.scope!=='nexus_host_only'||sample.data_simulated!==false)throw Error('invalid sample');
        setTelemetry(sample);setTelemetryError(null);
      }catch(e){
        if(!alive)return;
        setTelemetry(null);setTelemetryError('Host telemetry unavailable — no readings are being inferred.');
        if(e instanceof ApiError&&e.status===401){setSession(null);setPhase('login');}
      }finally{inFlight=false;}
    }
    liveRefresh.current=()=>void read();
    void read();
    const timer=window.setInterval(()=>void read(),5000);
    return()=>{alive=false;liveRefresh.current=()=>{};window.clearInterval(timer);};
  },[phase,page,session?.username]);
  // This endpoint is served by Auth; the package label survives Core outages.
  useEffect(()=>{
    if(phase!=='ready'||!session){setInstalledBuild(null);return;}
    let alive=true,inFlight=false;
    setInstalledBuild(null);
    async function read(){
      if(!alive||inFlight)return;
      inFlight=true;
      try{
        const result=await api.buildInfo();
        if(alive)setInstalledBuild(buildLabel(result)!=='Build unavailable'?result:null);
      }catch(e){
        if(alive){setInstalledBuild(null);if(e instanceof ApiError&&e.status===401){setSession(null);setPhase('login');}}
      }finally{inFlight=false;}
    }
    buildRefresh.current=()=>void read();
    void read();
    const timer=window.setInterval(()=>void read(),30000);
    return()=>{alive=false;buildRefresh.current=()=>{};window.clearInterval(timer);};
  },[phase,session?.username]);
  async function login(user:string,password:string){await api.login(user,password);const me=await api.me();setSession(me);setPhase('ready');setPage(window.location.hash==='#components'?'components':'overview');}
  async function downloadSupport(){
    if (session?.role !== 'owner') return;
    try {
      const bundle = await api.diagnostics();
      if (bundle.format !== 'nexus-redacted-support-bundle-v1' || bundle.contains_secrets !== false || bundle.contains_network_identifiers !== false) {
        throw new Error('Unexpected support report format');
      }
      const blob = new Blob([JSON.stringify(bundle,null,2) + '\n'], {type:'application/json'});
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;link.download = `nexus-support-${new Date().toISOString().slice(0,10)}.json`;
      document.body.appendChild(link);link.click();link.remove();
      window.setTimeout(()=>URL.revokeObjectURL(url),1000);
    } catch { setTelemetryError('Could not download the redacted support report. Nexus Core may be unavailable.'); }
  }
  async function logout(){if(session){try{await api.logout(session.csrf);}catch{/* Local session still cleared in UI; server cookie expires independently. */}}setSession(null);setModules(null);setTelemetry(null);setNetwork(null);setDisks(null);setBackupTargets(null);setHistory(null);setChecked(null);setPhase('login');}
  if(phase==='loading')return <Loading/>;
  if(phase==='setup')return <Setup onComplete={()=>{void api.me().then(me=>{setSession(me);setPage('server-setup');setPhase('ready');}).catch(()=>setPhase('login'));}}/>;
  if(phase==='offline')return <Offline message={startupError}/>;
  if(phase==='login'||!session)return <Login onLogin={login}/>;
  const cap=modules?.find(x=>x.id===CAPABILITY_BY_PAGE[page]);
  const current=PAGES.find(x=>x.id===page) ?? PAGES[0];
  const transport=window.location.protocol==='https:'?'HTTPS':'HTTP';
  return <div className={`shell ${dark?'theme-dark':''} ${page==='storage'?'storage-active':''}`}>
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <header className="console-header"><div className="console-header-row">
      <div className="console-brand"><GlassIcon name="brand"/><span className="console-brand-text"><strong>Nexus <span>NX</span></strong><small>HOME SERVER CONSOLE</small></span></div>
      <div className="header-build"><span>GENESIS · PRE-ALPHA</span><strong aria-label="Installed Nexus build">{buildLabel(installedBuild)}</strong></div>
        <ServerClock/>
      <div className="header-actions"><span className="header-transport" title="Check your browser's certificate indicator">{transport}</span>
        {session.role==='owner'&&<button className="header-link" onClick={()=>setPage('server-setup')}><Icon name="server" size={15}/> Server setup</button>}
        <button className="header-link" onClick={()=>setPage('settings')}><Icon name="settings" size={15}/> My account</button>
        <button className="icon-button header-icon" onClick={()=>setDark(x=>!x)} aria-label={dark?'Switch to light theme':'Switch to dark theme'} title={dark?'Switch to light theme':'Switch to dark theme'}><Icon name={dark?'sun':'moon'}/></button>
        <span className="header-account"><span className="mini-avatar">{session.username.charAt(0).toUpperCase()}</span><span><strong>{session.username}</strong><small>{session.role} account</small></span></span>
        <button className="icon-button header-icon" onClick={()=>void logout()} aria-label="Sign out" title="Sign out"><Icon name="logout"/></button>
      </div>
    </div><nav className="top-nav" aria-label="Main navigation">{([
      ['overview','Overview','overview'], ['backups','Computers & Backup','backups'], ['recovery','Recovery','recovery'],
      ['users','User Accounts','users'], ['shares','Shared Folders','shares'], ['storage','Server Storage','storage'],
      ['apps','Applications','docker'], ['components','Components','components'], ['virtualisation','Virtual Machines','vms'], ['network','Network Health','health']
    ] as [Page,string,string][]).map(([id,label,art])=>{
      const item=PAGES.find(entry=>entry.id===id)!;
      return <button type="button" key={id} className={`top-nav-button ${page===id?'selected':''}`} aria-label={label===item.name?label:`${label} (${item.name})`} aria-current={page===id?'page':undefined} onClick={()=>setPage(id)}>{id==='components'?<span className="glass-icon"><Icon name="server" size={32}/></span>:<GlassIcon name={art}/>}<span>{label}</span></button>;
    })}</nav></header>
    <div className="workspace"><div className="console-toolbar"><button className="btn btn-light btn-small" disabled={refreshing} onClick={()=>{void refresh();liveRefresh.current();buildRefresh.current();}}><Icon name="refresh" size={15}/><span>{refreshing?'Checking…':'Refresh'}</span></button><span><Icon name="lock" size={13}/> Nexus console</span></div>
      <main id="main-content" tabIndex={-1} className="main-content"><header className="topbar"><div className="topbar-text"><span className="eyebrow">NEXUS CONSOLE / {page==='overview'?'DASHBOARD':current.group}</span><h1>{page==='storage'?'Set up storage':current.name}</h1>{page==='overview'&&<p>Everything at home. All in one place.</p>}{page==='storage'&&<p>Choose drives and a layout. System disks are protected.</p>}</div><span className="last-checked"><Icon name="clock" size={14}/> Last checked {timeLabel(checked)}</span></header>
        {page==='overview'?<Overview modules={modules} checked={checked} error={apiError} telemetry={telemetry} telemetryError={telemetryError} network={network} networkError={networkError} history={history} period={networkPeriod} onPeriod={setNetworkPeriod} disks={disks} diskError={disksError} owner={session.role === 'owner'} onDownload={()=>void downloadSupport()} onNavigate={setPage}/>:page==='storage'?<DiskInventoryPage report={disks} error={disksError} targets={backupTargets} targetError={backupTargetsError} smb={smbStatus} smbError={smbStatusError} owner={session.role==='owner'} csrf={session.csrf} onRefresh={refreshAfterStorage}/>:page==='shares'?<SharedFoldersPage smb={smbStatus} error={smbStatusError} targets={backupTargets} targetsError={backupTargetsError} onOpenStorage={()=>setPage('storage')} owner={session.role==='owner'} csrf={session.csrf}/>:page==='network'?<NetworkPage live={network} history={history} period={networkPeriod} onPeriod={setNetworkPeriod} error={networkError} checked={checked}/>:page==='users'?<UserAdmin me={session}/>:page==='server-setup'?<ServerSetup me={session} targets={backupTargets} onDashboard={()=>setPage('overview')}/>:page==='settings'?<Account me={session} onSignedOut={()=>{setSession(null);setPhase('login');}}/>:page==='components'?<MaintenancePage me={session} onApplications={()=>setPage('apps')} onVMs={()=>setPage('virtualisation')} onBackups={()=>setPage('backups')} onStorage={()=>setPage('storage')} onSetup={()=>setPage('server-setup')}/>:page==='apps'?<ApplicationsPage owner={session.role==='owner'} csrf={session.csrf} onNavigate={setPage}/>:page==='virtualisation'?<VirtualMachinesPage owner={session.role==='owner'} csrf={session.csrf}/>:<><ErrorMessage message={apiError}/><ModulePage id={CAPABILITY_BY_PAGE[page]||'backup'} cap={cap} owner={session.role==='owner'} csrf={session.csrf}/></>}
      </main><footer className="footer"><span><Icon name="shield" size={15}/> Project Nexus · Local console · No sample data presented as live</span><span>Installed {buildLabel(installedBuild)} · Connection {checked?'checked':'unverified'}</span></footer>
    </div>
  </div>;
}
