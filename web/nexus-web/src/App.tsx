import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import {
  api, ApiError, confidence, capabilityLabel,
  type ActivityRecord, type Capability, type Me, type UserRecord, type HostTelemetry, type NetworkLive, type NetworkHistory, type DiskInventory, type BackupTargets, type SmbServiceStatus, type InstalledBuild
} from './api';
import { reviewObservedTarget } from './backupReview';
import ServerSetup from './ServerSetup';
import { addHostPoint, trendPath, observedPercent, gpuKey, buildLabel, cpuTeam, type HostPoint } from './hostReadings';

type Page = 'overview' | 'backups' | 'recovery' | 'storage' | 'network' | 'apps' | 'virtualisation' | 'users' | 'settings' | 'server-setup';
type IconName = 'grid' | 'backup' | 'recovery' | 'storage' | 'network' | 'app' | 'vm' | 'users' | 'settings' | 'shield' | 'logout' | 'refresh' | 'lock' | 'moon' | 'sun' | 'alert' | 'check' | 'clock' | 'arrow' | 'server' | 'sparkles' | 'cpu' | 'memory' | 'gpu';
const PAGES: { id: Page; name: string; icon: IconName; group: string }[] = [
  { id: 'overview', name: 'Server overview', icon: 'grid', group: 'CONSOLE' },
  { id: 'backups', name: 'Computer backups', icon: 'backup', group: 'PROTECTION' },
  { id: 'recovery', name: 'Recovery centre', icon: 'recovery', group: 'PROTECTION' },
  { id: 'storage', name: 'Drive Extender', icon: 'storage', group: 'STORAGE' },
  { id: 'network', name: 'Network insights', icon: 'network', group: 'SERVER' },
  { id: 'apps', name: 'Applications', icon: 'app', group: 'SERVER' },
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
  applications: { title: 'Application centre', summary: 'Install and administer curated container applications.', milestone: 'B032–B033', details: ['Docker and Compose lifecycle', 'Persistent application volumes', 'Reviewed home-server templates'] },
  virtualisation: { title: 'Virtual machines', summary: 'Manage optional Linux and Windows guests through KVM.', milestone: 'B034–B035', details: ['libvirt guest management', 'Protected local console', 'Verified VM backup and restore'] }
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
function Tile({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`tile ${className}`}>{children}</section>;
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

function ModulePage({ id, cap }: { id: string; cap?: Capability }) {
  const content = MODULE_COPY[id];
  if (!content) return null;
  return <div className="content-stack"><Tile className="module-hero"><div className="module-hero-top"><span className="eyebrow">MODULE · {content.milestone}</span><Status cap={cap}/></div><h2>{content.title}</h2><p>{content.summary}</p><div className="notice"><Icon name="alert" size={20}/><div><strong>Live integration is not available in this build.</strong><br/>This screen never substitutes demo figures for actual host or backup status. {cap?.state === 'detected_unverified' ? 'The Recovery service responds, but no restore has been validated.' : 'The provider has not been integrated.'}</div></div></Tile>
    <Tile><div className="tile-title"><span><Icon name="sparkles"/> Planned capabilities</span><span className="tag">Roadmap {content.milestone}</span></div><div className="feature-list">{content.details.map(x=><div key={x}><span className="empty-circle"/>{x}<span className="feature-qualifier">Planned</span></div>)}</div></Tile></div>;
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
function HostSnapshot({ metrics, message, owner, onDownload }: { metrics: HostTelemetry | null;
  message: string | null; owner: boolean; onDownload: () => void }) {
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
    {key:'cpu',name:'CPU load',icon:'cpu',tone:team?.tone||'blue',label:cpu?percentage(cpu.usage_percent,cpu.status):'Unavailable',
      note:hardware?.cpu_model||'Processor model unavailable',detail:cpu?.logical_cores?cpu.logical_cores+' logical CPUs':'',value:observedPercent(cpu?.usage_percent,cpu?.status)},
    {key:'memory',name:'Memory used',icon:'memory',tone:'violet',label:memory?percentage(memory.usage_percent,memory.status):'Unavailable',
      note:memory?.status==='available'?sizeText(memory.used_bytes)+' / '+sizeText(memory.total_bytes):'Memory reading unavailable',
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
  return <Tile className="telemetry-panel glass-host-panel"><div className="tile-title host-heading"><span><Icon name="server"/> Live host readings</span><span className="tag">{valid?'Linux · Latest sample':'No verified sample'}</span></div>
    {message ? <div className="error-note" role="status"><Icon name="alert" size={16}/><span><span>{message}</span> Check <code>sudo nexus-doctor core-check</code> on the server.</span></div> : null}
    <div className="host-identity"><div className="host-identity-icon"><Icon name="server" size={24}/></div><div className="host-identity-details"><strong>{machine||'Nexus host'}</strong><p>{valid ? `${metrics.system?.os || 'OS unavailable'}${metrics.system?.debian_version?' · Release '+metrics.system.debian_version:''} · Kernel ${metrics.system?.kernel || 'unavailable'} · ${metrics.system?.architecture || 'architecture unknown'}` : 'Operating system details unavailable'}</p></div>{team&&<span className={'host-team host-team-'+team.tone} title={'Processor vendor: '+team.vendor}><Icon name="cpu" size={17}/><span>{team.name} <small>{team.vendor}</small></span></span>}</div>
    <div className="telemetry-grid host-card-grid" aria-label="Live host telemetry">{cards.map(card=>{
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
    })}</div>
    <div className="telemetry-bottom"><div className="telemetry-sensors"><strong>Temperatures</strong>{valid && metrics.temperatures?.status === 'available' && metrics.temperatures.readings.length > 0
      ? <div className="telemetry-readings host-sensor-readings">{metrics.temperatures.readings.slice(0,8).map((sensor,i)=><span key={`${sensor.label}-${i}`}>{sensor.label}: <strong>{Number.isFinite(sensor.celsius) ? sensor.celsius.toFixed(1) + '°C' : 'Unavailable'}</strong></span>)}</div>
      : <p className="small-muted">No accessible temperature sensors. This does not imply a cool or healthy system.</p>}</div>
      <div className="telemetry-services"><strong>Nexus services</strong>{valid ? <div className="telemetry-readings host-service-readings">{Object.entries(metrics.services || {}).map(([name,state])=><span key={name}><i className={'host-service-dot host-service-'+(state==='active'?'active':state==='failed'?'failed':'other')}/>{name}: <strong>{state === 'active' ? 'Running' : state === 'inactive' ? 'Inactive' : state === 'failed' ? 'Failed' : state === 'not_installed' ? 'Not installed' : state === 'activating' ? 'Starting' : state === 'deactivating' ? 'Stopping' : state === 'reloading' ? 'Reloading' : state === 'maintenance' ? 'Maintenance' : 'Unknown'}</strong></span>)}</div>
        : <p className="small-muted">Service status unavailable.</p>}</div></div>
    <HostDetails metrics={valid ? metrics : null}/>
    <div className="telemetry-foot"><span>{valid ? `Host-only sample · ${metrics.sampled_at}` : 'No verified host readings'} · Refresh ~5s · Trends from this browser session only</span>
      {owner && <button type="button" className="btn btn-subtle btn-small" onClick={onDownload}>Download redacted support report</button>}
    </div>
  </Tile>;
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
        p.rx_bytes < 0 || p.tx_bytes < 0 || p.start_epoch > lastBucket + bucket) continue;
    const time = Math.floor(p.start_epoch/bucket)*bucket;
    const r=grouped.get(time)||{rx:0,tx:0,covered:0};
    r.rx+=p.rx_bytes;r.tx+=p.tx_bytes;r.covered+=p.observed_seconds;grouped.set(time,r);
  }
  const rows=Array.from({length:count},(_,i)=>{
    const t=lastBucket-(count-1-i)*bucket;
    return {t,volume:grouped.get(t)};
  });
  const max=Math.max(1,...rows.flatMap(x=>[x.volume?.rx||0,x.volume?.tx||0]));
  const sum=rows.reduce((x,v)=>({rx:x.rx+(v.volume?.rx||0),tx:x.tx+(v.volume?.tx||0)}),{rx:0,tx:0});
  return <><div className="net-history-totals"><span>Received <strong>{trafficVolume(sum.rx)}</strong></span><span>Sent <strong>{trafficVolume(sum.tx)}</strong></span></div>
    <div className="net-chart" role="img" aria-label={`${history.period} host physical network traffic, received ${trafficVolume(sum.rx)}, sent ${trafficVolume(sum.tx)}`}>
      {rows.map(({t,volume})=><div className="net-bar-group" key={t} title={`${new Date(t*1000).toLocaleString('en-GB')}: ${volume ? trafficVolume(volume.rx)+' received, '+trafficVolume(volume.tx)+' sent' : 'No measured data'}`}>
        <span className="net-bar net-bar-rx" style={{height:volume ? `${Math.max(1,volume.rx/max*100)}%`:'0%'}}/><span className="net-bar net-bar-tx" style={{height:volume ? `${Math.max(1,volume.tx/max*100)}%`:'0%'}}/>
      </div>)}</div>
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
      <p className="small-muted">Persistent on-device SQLite history; 5-minute samples for 24h and hourly samples for 7d. Display bars aggregate measured volumes into 30-minute / six-hour intervals. Gaps mean not measured, not zero traffic.</p>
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

function DiskInventoryPage({report,error,targets,targetError,smb,smbError}:{report:DiskInventory|null;error:string|null;targets:BackupTargets|null;targetError:string|null;smb:SmbServiceStatus|null;smbError:string|null}) {
  const [selectedMount,setSelectedMount] = useState('');
  const [minimumFreeGiB,setMinimumFreeGiB] = useState('100');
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
  return <div className="content-stack">
    <div className="section-top"><div><span className="eyebrow">STORAGE / B010</span><h2>Disk inventory</h2></div><span className="tag">Read-only · no disk actions</span></div>
    <Tile>
      <div className="tile-title"><span><Icon name="storage"/> Host disk inventory</span><span className="tag">{report?.device_count ?? '—'}{report?.inventory_truncated ? '+' : ''} disks</span></div>
      <ErrorMessage message={error}/>
      <p className="small-muted">Linux sysfs and udev metadata. SMART probe: <strong>{report?.smart_monitoring==='enabled'?'Recent observations':report?.smart_monitoring==='stale'?'Stale · not trusted':'Not available'}</strong>. Mount locations are only those visible inside the Nexus Core service namespace.</p>
      {report?.status==='unavailable' && <p className="small-muted">The kernel block inventory is unavailable. No disks are being inferred.</p>}
      {report?.inventory_truncated && <div className="notice inventory-warning" role="status"><Icon name="alert" size={18}/><span>Disk inventory is incomplete. Identity uniqueness and SMART association cannot be verified for the displayed disks.</span></div>}
      {observed && <div className="inventory-summary" aria-label="Summary of displayed disks">
        <div><small>Displayed disks</small><strong>{observed.length}</strong></div>
        <div><small>Identity conflicts</small><strong>{identityConflicts}</strong></div>
        <div><small>SMART reports failed</small><strong>{smartFailed}</strong></div>
        <div><small>SMART unverified</small><strong>{smartUnknown}</strong></div>
      </div>}
      {observed && <p className="small-muted">Counts describe only the displayed observations. A reported ID or SMART pass does not verify a disk or backup.</p>}
      <div className="disk-list">
        {report?.disks.map(d=><article className="disk-item" key={d.name}>
          <div className="disk-heading"><div><strong>{d.model || d.name}</strong><div className="small-muted">{d.name} · {d.media.toUpperCase()} · {size(d.capacity_bytes)} · {d.partitions.length} partitions</div></div>
            <span className={d.smart.status==='available' && d.smart.health==='failed'?'disk-state disk-state-failed':
              d.smart.status==='available' && d.smart.health==='passed'?'disk-state disk-state-passed':'disk-state'}>{smartLabel(d)}</span></div>
          <div className="disk-facts">
            <div><small>SMART temperature</small><strong>{d.smart.status==='available' && d.smart.temperature_c!==null?`${d.smart.temperature_c} °C`:'Unavailable'}</strong></div>
            <div><small>Disk identity</small><strong>{d.identity_status==='unique_reported'?'Reported · verify':d.identity_status==='duplicate_reported_id'?'Duplicate ID':d.identity_status==='inventory_incomplete'?'Inventory incomplete':'ID unavailable'}</strong></div>
            <div><small>Storage use</small><strong>{role(d.assignment)}</strong></div>
          </div>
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
      </div>
      {report?.status==='available' && report.disks.length===0 && <p className="small-muted">No supported physical-looking block disks were reported by the host.</p>}
      <p className="small-muted">A reported WWID or UUID can be missing, duplicated or stale. Possible unused drives are never automatically approved for Drive Extender or formatting. The optional SMART probe runs outside Core and does not perform self-tests.</p>
    </Tile>
    <Tile>
      <div className="tile-title"><span><Icon name="backup"/> Backup destination preflight</span><span className="tag">B011 · Read-only</span></div>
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
    <Tile><div className="tile-title"><span><Icon name="shield"/> Drive Extender & Guardian</span><span className="tag">B022–B031 · Planned</span></div>
      <p>Mixed-size drive pooling, balancing, and independently verified per-folder protection remain future builds. No device is considered protected or safe to erase based on discovery alone.</p></Tile>
  </div>;
}

function Overview({ modules, checked, error, telemetry, telemetryError, network, networkError, owner, onDownload, onNavigate }:
 { modules: Capability[] | null; checked: Date | null; error: string | null; telemetry: HostTelemetry | null;
   telemetryError: string | null; network:NetworkLive|null; networkError:string|null;
   owner: boolean; onDownload: () => void; onNavigate: (p: Page)=>void }) {
  const get = (id: string) => modules?.find(x=>x.id===id);
  const highlights: { id: string; icon: IconName; title: string; desc: string; page: Page }[] = [
    { id: 'core', icon: 'server', title: 'Nexus Core', desc: 'Local configuration & capability service', page: 'overview' },
    { id: 'recovery', icon: 'recovery', title: 'Recovery', desc: 'Local rescue service detection', page: 'recovery' },
    { id: 'backup', icon: 'backup', title: 'Computer backups', desc: 'UrBackup integration', page: 'backups' },
    { id: 'storage', icon: 'storage', title: 'Drive Extender', desc: 'Mixed-disk storage and Guardian', page: 'storage' }
  ];
  return <div className="content-stack"><div className="overview-banner"><div><span className="eyebrow bright">NEXUS GENESIS · PRE-ALPHA</span><h2>Your server, clearly.</h2><p>One home for your backups, storage and recovery—with honest status from the services actually connected.</p><div className="banner-sub"><Icon name="shield" size={16}/> Local and private-network management</div></div><div className="banner-motif" aria-hidden="true"><Icon name="sparkles" size={94}/></div></div>
    <ErrorMessage message={error}/>
    <HostSnapshot metrics={telemetry} message={telemetryError} owner={owner} onDownload={onDownload}/>
    <div className="section-top"><div><span className="eyebrow">SERVER SNAPSHOT</span><h3>Platform health</h3></div><span className="last-checked"><Icon name="clock" size={16}/> Last checked {timeLabel(checked)}</span></div>
    <div className="stat-grid">{highlights.map(item => <button type="button" className="stat-card tile" key={item.id} onClick={()=>onNavigate(item.page)}><div className="stat-icon"><Icon name={item.icon} size={22}/></div><div className="stat-name">{item.title}</div><div className="stat-desc">{item.desc}</div><div className="stat-bottom"><Status cap={get(item.id)}/><Icon name="arrow" size={17}/></div></button>)}</div>
    <div className="lower-grid"><TrafficSummary live={network} error={networkError} compact onOpen={()=>onNavigate('network')}/>
      <Tile><div className="tile-title"><span><Icon name="shield"/> Guardian protection</span><span className="tag">B026–B029</span></div><div className="guardian-bubble"><Icon name="shield" size={28}/><div><strong>Folder protection not verified</strong><small>Guardian's policy planner exists, but no replica-worker data is connected.</small></div></div><div className="divider-line"/><p className="small-muted">Requested 2× / 3× copies are never labelled protected until independent replicas are actually checked.</p><button className="text-action" onClick={()=>onNavigate('storage')}>View storage roadmap <Icon name="arrow" size={16}/></button></Tile></div>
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

export default function App(){
  const [phase,setPhase]=useState<'loading'|'setup'|'login'|'ready'|'offline'>('loading');
  const [startupError,setStartupError]=useState('The local authentication gateway cannot be reached.');
  const [session,setSession]=useState<Me|null>(null);
  const [page,setPage]=useState<Page>('overview');
  const [dark,setDark]=useState(false);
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
      if (targetResult.status === 'fulfilled' && targetResult.value.source === 'linux_mountinfo_statvfs_read_only' &&
          targetResult.value.data_simulated === false && targetResult.value.privileged_actions === false && Array.isArray(targetResult.value.mounts)) {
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
  async function login(user:string,password:string){await api.login(user,password);const me=await api.me();setSession(me);setPhase('ready');setPage('overview');}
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
  let lastGroup='';
  return <div className={`shell ${dark?'theme-dark':''}`}>
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <aside className="sidebar"><div className="brand"><span className="brand-mark"><Icon name="sparkles" size={24}/></span><span>NEXUS<span className="brand-separator">/</span><small>CONSOLE</small></span></div>
      <div className="sidebar-tag"><span>GENESIS PRE-ALPHA</span><strong className="installed-build" aria-label="Installed Nexus build">{buildLabel(installedBuild)}</strong><small>Installed package · dpkg</small></div>
      <nav aria-label="Main navigation">{PAGES.filter(item=>item.id!=='server-setup'||session.role==='owner').map(item=>{const header=lastGroup!==item.group;lastGroup=item.group;return <div key={item.id}>{header&&<div className="nav-group">{item.group}</div>}<button type="button" className={`nav-button ${page===item.id?'selected':''}`} aria-current={page===item.id?'page':undefined} onClick={()=>setPage(item.id)}><Icon name={item.icon} size={18}/><span>{item.name}</span>{page===item.id&&<span className="nav-active-dot"/>}</button></div>;})}</nav>
      <div className="sidebar-foot"><span className="mini-avatar">{session.username.charAt(0).toUpperCase()}</span><div><strong>{session.username}</strong><small>{session.role} account</small></div><button className="icon-button" onClick={()=>void logout()} aria-label="Sign out" title="Sign out"><Icon name="logout"/></button></div>
    </aside>
    <div className="workspace"><header className="topbar"><div className="topbar-text"><span className="eyebrow">NEXUS / {current.group}</span><h1>{current.name}</h1><span className="mobile-build">Installed: {buildLabel(installedBuild)}</span></div><div className="topbar-actions"><span className="secure-indicator"><Icon name="lock" size={15}/> SECURE HTTPS</span><button className="icon-button" onClick={()=>setDark(x=>!x)} aria-label={dark?'Switch to light theme':'Switch to dark theme'}><Icon name={dark?'sun':'moon'}/></button><button className="btn btn-light" disabled={refreshing} onClick={()=>{void refresh();liveRefresh.current();buildRefresh.current();}}><Icon name="refresh" size={17}/><span>{refreshing?'Checking…':'Refresh'}</span></button></div></header>
      <main id="main-content" tabIndex={-1} className="main-content">
        {page==='overview'?<Overview modules={modules} checked={checked} error={apiError} telemetry={telemetry} telemetryError={telemetryError} network={network} networkError={networkError} owner={session.role === 'owner'} onDownload={()=>void downloadSupport()} onNavigate={setPage}/>:page==='storage'?<DiskInventoryPage report={disks} error={disksError} targets={backupTargets} targetError={backupTargetsError} smb={smbStatus} smbError={smbStatusError}/>:page==='network'?<NetworkPage live={network} history={history} period={networkPeriod} onPeriod={setNetworkPeriod} error={networkError} checked={checked}/>:page==='users'?<UserAdmin me={session}/>:page==='server-setup'?<ServerSetup me={session} targets={backupTargets} onDashboard={()=>setPage('overview')}/>:page==='settings'?<Account me={session} onSignedOut={()=>{setSession(null);setPhase('login');}}/>:<><ErrorMessage message={apiError}/><ModulePage id={CAPABILITY_BY_PAGE[page]||'backup'} cap={cap}/></>}
      </main><footer className="footer"><span><Icon name="shield" size={15}/> Project Nexus · Local console · No sample data presented as live</span><span>Connection {checked?'checked':'unverified'}</span></footer>
    </div>
  </div>;
}
