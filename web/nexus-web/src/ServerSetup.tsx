import { useCallback, useEffect, useState, type FormEvent, useRef } from 'react';
import HardwarePerformance from './HardwarePerformance';
import CloudflareTunnelSetup from './CloudflareTunnelSetup';
import { api, ApiError, SESSION_SETUP_ACTIONS, type BackupTargets, type Me, type SetupAction, type SetupStatus } from './api';

type Pending = {action:SetupAction;args:Record<string,string|number>;description:string};
const advisory = new Set<SetupAction>(['network-review','backup-review','finish']);
const needsPassword=(action:SetupAction)=>!advisory.has(action)&&!SESSION_SETUP_ACTIONS.has(action);

export default function ServerSetup({me,targets,onDashboard}: {me:Me;targets:BackupTargets|null;onDashboard:()=>void}) {
  const [status,setStatus]=useState<SetupStatus|null>(null);
  const [error,setError]=useState<string|null>(null);
  const [pending,setPending]=useState<Pending|null>(null);
  const [password,setPassword]=useState('');
  const [sending,setSending]=useState(false);
  const [hostname,setHostname]=useState('');
  const [iface,setIface]=useState('');
  const [mode,setMode]=useState('keep_current');
  const [rdpUser,setRdpUser]=useState('');
  const [mount,setMount]=useState('');
  const [minimum,setMinimum]=useState(100);
  const [section,setSection]=useState<'network'|'services'|'health'|'power'|'hardware'|'storage'|'remote'|'review'>('network');
  const refreshing=useRef(false);
  const refresh=useCallback(async()=>{
    if(refreshing.current)return;
    refreshing.current=true;
    try {
      const report=await api.setupStatus();
      if(report.ok!==true || report.storage_approved!==false || report.client_login_verified!==false || report.progress.version!==1) throw Error('invalid status');
      setStatus(report);setError(null);
    } catch {setStatus(null);setError('Setup controller unavailable. No service or completion state is being inferred.');}
    finally{refreshing.current=false;}
  },[]);
  useEffect(()=>{
    if(me.role!=='owner')return;
    void refresh();
    const interval=window.setInterval(()=>void refresh(),8000);
    return()=>window.clearInterval(interval);
  },[refresh,me.role]);
  const busy=sending||status?.progress.job?.state==='running';
  function prepare(action:SetupAction,args:Pending['args'],description:string){
    if(!status||busy)return;
    setPassword('');setError(null);setPending({action,args,description});
  }
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(!pending||!status||busy)return;
    setSending(true);setError(null);
    try{
      const response=await api.setupAction(me.csrf,pending.action,pending.args,needsPassword(pending.action)?password:'');
      if(response.ok!==true)throw Error('refused');
      setPending(null);
      await refresh();
    }catch(e){
      setError(e instanceof ApiError&&e.status===403?'Request refused. Verify your owner password and session.':'Request refused or connection lost. Refresh observed status before retrying.');
    }finally{setPassword('');setSending(false);}
  }
  if(me.role!=='owner')return <section className="tile"><h2>Access restricted</h2><p>Only the Nexus owner can configure this server.</p></section>;
  const progress=status?.progress;
  const job=progress?.job;
  const rd=status?.rdp;
  const native=status?.gnome_rdp;
  const nativeBusy=!!native?.managed || ['active_lan','unmanaged_active','review_required'].includes(native?.state||'');
  const xrdpIdle=rd?.state==='disabled'||rd?.state==='not_installed';
  const smart=status?.smart;
  const health=status?.health;
  const power=status?.power;
  const observed=(value:boolean|null|undefined)=>value===true?'Yes':value===false?'No':'Unknown';
  const selected=iface||progress?.network_review?.interface||'';
  const selectedMode=iface?mode:progress?.network_review?.mode||mode;
  const existing=targets?.status==='available'?targets.mounts:[];
  return <div className="content-stack server-setup">
    <section className="tile setup-heading"><span className="eyebrow">GUIDED SERVER CONFIGURATION</span>
      <h2>{progress?.finished?'Manage your Nexus':'Make Nexus yours.'}</h2>
      <p>Configure your host, select optional services and review existing storage. Progress is saved on the server; you can close this page and resume later.</p>
      <div className="setup-tabs" aria-label="Setup sections">
        {(['network','services','health','power','hardware','storage','remote','review'] as const).map((key,i)=><button key={key} type="button" aria-pressed={section===key} className={'btn '+(section===key?'btn-primary':'')} onClick={()=>setSection(key)}>{i+1}. {key==='network'?'Server & network':key==='services'?'Optional services':key==='health'?'System health':key==='power'?'Power management':key==='hardware'?'Hardware & performance':key==='storage'?'Storage review':key==='remote'?'Remote access':'Finish'}</button>)}
      </div>
      <button className="text-action" onClick={()=>void refresh()}>Refresh observed status</button>
    </section>
    {error&&<div role="alert" className="error-note">{error}</div>}
    {!status?<section className="tile"><h3>Waiting for the setup controller</h3><p>Run the Nexus Setup launcher once after upgrading to authorise the local controller. Existing owner credentials are preserved.</p></section>:<>
    {job&&<section className="tile setup-job" aria-live="polite"><strong>Last action: {job.action.replaceAll('-',' ')} · {job.state}</strong><p>{job.message}</p>{job.state==='running'&&<progress aria-label="Setup action running"/>}</section>}
    {section==='hardware'&&<HardwarePerformance busy={!!busy} prepare={prepare}/>}
    {section==='remote'&&<CloudflareTunnelSetup status={status.cloudflare} busy={!!busy} prepare={prepare}/>}
    {section==='power'&&<>
      <section className="tile"><h3>Server power policy</h3>
        <p>Always on is the Nexus default. Systemd sleep and hibernation are blocked while the display can still blank or lock. Shutdown and restart remain available.</p>
        {!power?<p>Power status unavailable. Run <code>sudo nexus-power status</code> locally.</p>:<>
          <p>Requested policy: <strong>{power.sleep.requested.replaceAll('_',' ')}</strong> · Effective configuration: {power.sleep.blocked?'Sleep blocked':'Not verified as blocked'}</p>
          <button className="btn btn-primary" disabled={!!busy} onClick={()=>prepare('power-always-on',{},'Block systemd suspend, hibernate and hybrid sleep. No immediate suspend, reboot or display change.')}>Keep server awake</button>
          <button className="btn" disabled={!!busy} onClick={()=>prepare('power-allow-os-sleep',{},'Return sleep decisions to the operating system. This may make the server unreachable while idle. Existing administrator masks remain untouched. Use only with reliable local access.')}>Allow OS sleep policy</button>
          {Object.values(power.sleep.masked_targets).some(value=>value===true)&&<p className="small-muted">Existing systemd sleep target masks were observed. Nexus will not unmask them, even when OS sleep policy is selected.</p>}
          {power.sleep.requested==='always_on'&&!power.sleep.blocked&&<p role="status">An administrator override or incomplete observation needs local review. Do not assume the host is protected against sleep.</p>}
          <p className="small-muted">The effective configuration is observed; actual suspend was not attempted.</p>
        </>}
      </section>
      <section className="tile"><h3>Wake-on-LAN (optional)</h3>
        <p>Magic packets only, on compatible wired Ethernet with an active NetworkManager profile. This is independent of the always-on policy. Nexus does not wake on ordinary network traffic or configure Wake-on-WLAN.</p>
        {power&&<>
          {!power.wol.ethtool_installed&&<p>Install the optional ethtool package locally to inspect driver support.</p>}
          {!power.wol.networkmanager_installed&&<p>No NetworkManager control observed; use local network administration for persistent Wake-on-LAN.</p>}
          {power.wol.interfaces.length===0&&<p>No physical wired or wireless adapter observed.</p>}
          {power.wol.interfaces.map(adapter=><div key={adapter.interface} className="setup-network-list">
            <p><strong>{adapter.interface}</strong> · {adapter.kind==='wifi'?'Wi-Fi (not managed)':'Wired Ethernet'}</p>
            {adapter.kind==='wired'&&<><p>Magic-packet support: {observed(adapter.magic_supported)} · Driver mode: {adapter.driver_mode||'Unknown'} · Saved profile: {adapter.profile_mode||'Unknown'}</p>
              {adapter.configurable?<><button className="btn" disabled={!!busy||adapter.profile_mode==='magic'} onClick={()=>prepare('wol-enable',{interface:adapter.interface},'Save magic-packet Wake-on-LAN for '+adapter.interface+' in its existing active Ethernet profile. Applies on later activation; no network reconnect is triggered.')}>Enable Wake-on-LAN</button>
              <button className="btn" disabled={!!busy||adapter.profile_mode==='disabled'} onClick={()=>prepare('wol-disable',{interface:adapter.interface},'Save disabled Wake-on-LAN for '+adapter.interface+'. Applies on later activation; no network reconnect is triggered.')}>Disable Wake-on-LAN</button></>:<p className="small-muted">No compatible unambiguous Ethernet profile, or existing custom wake triggers require local review.</p>}
            </>}
          </div>)}
          {power.wol.truncated&&<p>Adapter observations are incomplete.</p>}
          <p className="small-muted">Saved configuration is applied on a later connection activation. Firmware, standby power and actual wake remain unverified. Keep the server awake until tested.</p>
        </>}
      </section>
    </>}
    {section==='health'&&<>
      <section className="tile"><h3>Core API readiness</h3>
        {health?.core?<><p>Service: <strong>{health.core.unit.active}</strong> · Local API: <strong>{health.core.api.state.replaceAll('_',' ')}</strong>{health.core.api.schema_version!==null?' · Database schema '+health.core.api.schema_version:''}</p>
          <p>{health.core.ready?'Core service and local API verified.':'Core readiness not verified. Inspect the server journal before changing state.'}{health.core.unit.exit_status?' · Last exit status: '+health.core.unit.exit_status:''}</p>
          {health.core.unit.exit_status==='78'&&<p role="status">Configuration or database path validation failed. Existing state is retained.</p>}</>:<p>Core readiness unavailable.</p>}
        <p>Local diagnostic: <code>sudo nexus-doctor core-check</code></p>
      </section>
      <section className="tile"><h3>Clock and time synchronisation</h3>
        {!health?<p>System health observations unavailable. Run <code>sudo nexus-doctor</code> locally.</p>:<>
          <p>Server time: <strong>{new Date(health.clock.epoch*1000).toISOString()}</strong> · {health.clock.timezone||'Timezone unknown'}</p>
          <p>Hardware RTC: {health.clock.rtc||'Not observed'}</p>
          <p>Clock plausible: <strong>{observed(health.clock.plausible)}</strong> · NTP available: {observed(health.clock.ntp_available)} · NTP active: {observed(health.clock.ntp_active)} · Synchronized: {observed(health.clock.synchronized)}</p>
          {(!health.clock.plausible||health.clock.synchronized!==true)&&<p role="status" className="small-muted">Time is not verified. Incorrect time can block HTTPS and RDP certificates. Review timedatectl locally; Nexus will not set the hardware clock or regenerate identities automatically.</p>}
        </>}
      </section>
      {health&&<>
        <section className="tile"><h3>TLS certificate health</h3>
          {Object.entries(health.certificates).map(([name,cert])=><div key={name}><p><strong>{name}</strong> · {cert.state.replaceAll('_',' ')}{cert.days_remaining!==null&&' · '+cert.days_remaining+' days remaining'}</p>{cert.not_after!==null&&<p className="small-muted">Expires {new Date(cert.not_after*1000).toISOString()}{cert.state==='valid'&&cert.days_remaining!==null&&cert.days_remaining<30?' · Renewal review recommended':''}</p>}</div>)}
          <p className="small-muted">Only public certificate metadata is shown. Existing trust is preserved; validity failures require clock or certificate review.</p>
        </section>
        <section className="tile"><h3>Management connectivity</h3>
          <p>LAN policy: <strong>{health.lan_state.replaceAll('_',' ')}</strong>{health.lan&&' · '+health.lan.address+' · '+health.lan.network}</p>
          <p>Hostnames: {health.hostnames.join(', ')||'Not available'}</p>
          <p>Observed TCP listeners: {health.listeners===null?'Unknown':health.listeners.join(', ')||'None'}</p>
          {Object.entries(health.units).map(([name,state])=><p key={name}><code>{name}</code> · {state.active} / {state.enabled}</p>)}
          <p className="small-muted">Listener observation is not proof of remote login. Check name resolution from the client.</p>
          <p>Local read-only diagnostics: <code>sudo nexus-doctor --dns</code></p>
          <p>Recover enabled services: <code>sudo nexus-doctor recover --confirm 'RECOVER ENABLED NEXUS'</code></p>
        </section>
      </>}
    </>}
    {section==='network'&&<>
      <section className="tile"><h3>Server identity</h3><p>Observed hostname: <strong>{status.hostname}</strong></p>
        <form className="field-form narrow-form" onSubmit={e=>{e.preventDefault();prepare('hostname',{name:hostname},'Change the server hostname to '+hostname+'. Existing IP addresses and routes are unchanged. The web console briefly restarts to update its hostname certificate; reconnect via the IP if needed.');}}>
          <label htmlFor="server-hostname">New hostname</label><input id="server-hostname" value={hostname} onChange={e=>setHostname(e.target.value)} placeholder={status.hostname} required maxLength={63}/>
          <button className="btn btn-primary" disabled={!!busy}>Apply hostname</button>
        </form><p className="small-muted">DNS or router hostname registration is not guaranteed. Continue using the verified HTTPS IP address.</p>
      </section>
      <section className="tile"><h3>Network interfaces</h3>
        {!status.network.available?<p>Network observations unavailable.</p>:status.network.interfaces.length===0?<p>No non-loopback interfaces observed.</p>:<div className="setup-network-list">{status.network.interfaces.map(n=><div key={n.name}><strong>{n.name} · {n.state}</strong><span>{n.addresses.join(', ')||'No IPv4 address'}</span><small>Default gateway: {n.default_gateway||'Not observed'}</small></div>)}</div>}
        <form className="field-form narrow-form" onSubmit={e=>{e.preventDefault();prepare('network-review',{interface:selected,mode:selectedMode},'Save a network preference. This does not apply IP, gateway or DNS changes.');}}>
          <label htmlFor="setup-interface">Management interface for review</label><select id="setup-interface" value={selected} onChange={e=>{setIface(e.target.value);setMode(progress?.network_review?.mode||'keep_current');}} required><option value="">Choose observed interface</option>{status.network.interfaces.map(n=><option key={n.name} value={n.name}>{n.name}</option>)}</select>
          <label htmlFor="setup-network-mode">Address configuration preference</label><select id="setup-network-mode" value={selectedMode} onChange={e=>{setIface(selected);setMode(e.target.value);}}><option value="keep_current">Keep current configuration</option><option value="dhcp_reservation">DHCP reservation (router)</option><option value="static_review">Static address — review only</option></select>
          <button className="btn btn-primary" disabled={!!busy||!selected}>Save network preference</button>
        </form>
        {progress?.network_review&&<p className="small-muted">Saved: {progress.network_review.interface} · {progress.network_review.mode.replaceAll('_',' ')}. {progress.network_review.note}</p>}
        <p className="small-muted">Live DHCP/static IP and route changes are not applied in this build; a rollback/reconnect mechanism is required first.</p>
        <button className="btn btn-primary" onClick={()=>setSection('services')}>Next: optional services</button>
      </section>
    </>}
    {section==='services'&&<>
      {native?.gnome&&<section className="tile"><h3>GNOME Remote Desktop (Wayland)</h3>
        <p><strong>Recommended on this GNOME host.</strong> Native GDM remote login over RDP avoids the separate XFCE session. Nexus does not change your local desktop or disable Wayland.</p>
        <p>Observed state: <strong>{native.state.replaceAll('_',' ')}</strong>{native.unit&&' · systemd '+native.unit}</p>
        {!xrdpIdle&&!native.managed&&<p className="small-muted">Disable the existing xrdp profile below before switching. Disconnect any existing RDP session first and retain local access.</p>}
        {native.state==='not_installed'&&<button className="btn btn-primary" disabled={!!busy||!xrdpIdle} onClick={()=>prepare('gnome-rdp-install',{},'Install GNOME Remote Desktop from configured APT repositories while its system unit is masked. No desktop replacement or package removals.')}>Install GNOME Remote Desktop</button>}
        {native.state==='unmanaged'&&!native.nft_available&&<p className="small-muted">The native LAN guard requires nftables. Install it locally after reviewing your existing firewall, then refresh.</p>}
        {native.state==='unmanaged'&&native.nft_available&&<button className="btn btn-primary" disabled={!!busy||!xrdpIdle} onClick={()=>prepare('gnome-rdp-prepare',{},'Create a dedicated firewall table restricting TCP/3389 to the selected LAN and a GNOME service startup guard. Existing firewall tables are not changed. Keep remote login disabled until native credentials and TLS are configured.')}>Prepare native LAN access</button>}
        {native.state==='prepared'&&<><p>Configure GNOME Remote Login credentials and TLS from the local GNOME Settings → System → Remote Desktop. Do not enable Desktop Sharing. Nexus never receives the native credentials.</p><p>LAN guard: {native.guard_verified?'Verified':'Not currently verified'} · Gateway credentials: {native.credentials_configured?'Observed':'Not verified'}</p><button className="btn btn-primary" disabled={!!busy||!xrdpIdle||!native.guard_verified||!native.credentials_configured||!native.certificate_fingerprint||native.port!==3389} onClick={()=>prepare('gnome-rdp-enable',{},'Enable the prepared native GNOME system Remote Login service on the guarded LAN. Use its gateway credentials, then sign into GDM with your Debian login.')}>Enable native Remote Login</button></>}
        {native.managed&&native.state!=='prepared'&&<button className="btn" disabled={!!busy} onClick={()=>prepare('gnome-rdp-disable',{},'Stop managed native GNOME Remote Login. This disconnects its remote sessions; credentials and the scoped LAN guard are retained.')}>Disable native Remote Login</button>}
        {native.state==='active_lan'&&<><p>Connect: <strong>{native.lan_address}:3389</strong> · {native.lan_subnet}</p>{native.certificate_fingerprint&&<code>{native.certificate_fingerprint}</code>}<p className="small-muted">The service and listener are observed, but client login is not independently verified.</p></>}
        {['unmanaged_active','review_required'].includes(native.state)&&<p className="small-muted">Existing or incomplete native configuration needs local review. Nexus will not adopt an active external service or overwrite its credentials.</p>}
      </section>}
      <section className="tile"><h3>Remote Desktop (xrdp / X11)</h3>
        <p>Observed state: <strong>{rd?.state.replaceAll('_',' ')}</strong> · systemd {rd?.unit.active}</p>
        <p>Alternative Debian 13 xrdp, Xorg and XFCE installation. Prefer native GNOME on GNOME/Wayland hosts. Enable only an existing normal Debian account. Nexus owner credentials are separate.</p>
        {rd?.state==='not_installed'&&<button className="btn btn-primary" disabled={!!busy||nativeBusy} onClick={()=>prepare('rdp-install',{},'Install xrdp, xorgxrdp, XFCE and session dependencies from configured APT repositories, with RDP masked during installation. No package removals.')}>Install Remote Desktop</button>}
        {rd?.state==='disabled'&&<form className="field-form narrow-form" onSubmit={e=>{e.preventDefault();prepare('rdp-enable',{user:rdpUser},'Allow the existing Debian account '+rdpUser+' to sign in over RDP on the approved internal LAN (or loopback if LAN access is disabled).');}}><label htmlFor="setup-rdp-user">Debian username</label><input id="setup-rdp-user" required maxLength={32} value={rdpUser} onChange={e=>setRdpUser(e.target.value)}/><button className="btn btn-primary" disabled={!!busy||nativeBusy}>Enable Remote Desktop</button></form>}
        {rd?.managed&&rd.state!=='disabled'&&<button className="btn" disabled={!!busy} onClick={()=>prepare('rdp-disable',{},'Stop and mask the managed RDP services. Existing accounts and files are retained.')}>Disable Remote Desktop</button>}
        {rd?.state==='unmanaged'&&<p className="small-muted">Existing or partial RDP configuration requires local review; Nexus will not overwrite it.</p>}
        {rd?.state==='active_lan'&&<><p>Connect directly: <strong>{rd.lan_address}:3389</strong></p><p>Allowed client subnet: {rd.lan_subnet}. No SSH tunnel required. Verify the TLS fingerprint before signing in.</p>{rd.certificate_fingerprint&&<code>{rd.certificate_fingerprint}</code>}<p className="small-muted">Client authentication has not been independently verified.</p></>}
        {rd?.state==='active_loopback'&&<><p>Observed listener: {rd.listeners.join(', ')}</p><code>ssh -N -L 127.0.0.1:3389:127.0.0.1:3389 user@server</code><p className="small-muted">Connect your RDP client to 127.0.0.1:3389. Client authentication is not independently verified.</p>{rd.certificate_fingerprint&&<code>{rd.certificate_fingerprint}</code>}</>}
      </section>
      <section className="tile"><h3>Disk health monitoring</h3><p>SMART tools: {smart?.tools_installed?'Installed':'Not observed'} · Nexus timer: {smart?.timer.active}</p>
        {!smart?.tools_installed?<button className="btn btn-primary" disabled={!!busy} onClick={()=>prepare('smart-install',{},'Install smartmontools without starting the distribution SMART service. No disk changes.')}>Install SMART tools</button>:<button className="btn btn-primary" disabled={!!busy||!['active','inactive'].includes(smart.timer.active)} onClick={()=>prepare(smart.timer.active==='active'?'smart-disable':'smart-enable',{},smart.timer.active==='active'?'Stop Nexus SMART sampling.':'Enable Nexus read-only SMART sampling. This may wake sleeping disks.')}>{smart.timer.active==='active'?'Disable SMART sampling':'Enable SMART sampling'}</button>}
      </section>
      <section className="tile"><h3>Backup and file sharing</h3><p>SMB, storage preparation and UrBackup remain separate experimental milestones. No share, repository or backup job is created by this wizard.</p><button className="btn btn-primary" onClick={()=>setSection('storage')}>Next: review storage</button></section>
    </>}
    {section==='storage'&&<section className="tile"><h3>Choose an existing backup destination for review</h3><p>Only currently observed mounts are offered. This is read-only; an independent disk and real restore must be verified separately.</p>
      {existing.length===0?<p>No eligible observations available. You can skip this step and return later.</p>:<form className="field-form narrow-form" onSubmit={e=>{e.preventDefault();prepare('backup-review',{mount,minimum_gib:minimum},'Review current capacity and safety warnings for '+mount+'. No files or permissions are changed.');}}>
        <label htmlFor="setup-mount">Observed mountpoint</label><select id="setup-mount" required value={mount} onChange={e=>setMount(e.target.value)}><option value="">Choose mountpoint</option>{existing.map((n,i)=><option key={n.mountpoint+'-'+i} value={n.mountpoint}>{n.mountpoint} · {n.filesystem} · {n.available_bytes===null?'Capacity unknown':Math.round(n.available_bytes/1073741824)+' GiB free'}</option>)}</select>
        <label htmlFor="setup-capacity">Minimum free space (GiB)</label><input id="setup-capacity" type="number" min={1} max={100000} required value={minimum} onChange={e=>setMinimum(Number(e.target.value))}/>
        <button className="btn btn-primary" disabled={!!busy||!existing.some(n=>n.mountpoint===mount)}>Review destination</button>
      </form>}
      {progress?.backup_review&&<div className="notice"><div><strong>Saved observation: {progress.backup_review.selected_mountpoint}</strong><p>{progress.backup_review.status.replaceAll('_',' ')} · {progress.backup_review.warnings.join(' · ')||'No preflight warning observed'}</p><p>Historical review only; never approved for automated backup.</p></div></div>}
      <button className="btn btn-primary" onClick={()=>setSection('remote')}>Next: remote access</button>
    </section>}
    {section==='remote'&&<button className="btn btn-primary" onClick={()=>setSection('review')}>Next: finish</button>}
    {section==='review'&&<section className="tile"><h3>Review setup</h3><p>Hostname: {status.hostname}</p><p>Network: {progress?.network_review?'Preference saved':'Not reviewed'}</p><p>Remote Desktop (xrdp): {rd?.state.replaceAll('_',' ')}</p>{native?.gnome&&<p>GNOME Remote Login: {native.state.replaceAll('_',' ')}</p>}<p>SMART sampling: {smart?.timer.active}</p><p>Storage: {progress?.backup_review?'Observation saved — not approved':'Skipped — not configured'}</p><p>Finishing setup does not approve backup storage, activate SMB or mark any restore verified.</p>
      {!progress?.finished&&<button className="btn btn-primary" disabled={!!busy} onClick={()=>prepare('finish',{},'Mark the first-run checklist finished. Optional steps may remain incomplete; nothing is automatically enabled.')}>Finish setup</button>}
      <button className="btn" onClick={onDashboard}>Open Glass dashboard</button>
    </section>}
    </>}
    {pending&&<section className="tile" aria-label="Confirm setup action"><h3>Confirm {pending.action.replaceAll('-',' ')}</h3><p>{pending.description}</p><form className="field-form narrow-form" onSubmit={submit}>
      {needsPassword(pending.action)&&<><label htmlFor="setup-owner-password">Confirm Nexus owner password</label><input id="setup-owner-password" type="password" autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)}/></>}
      <button className="btn btn-primary" disabled={!!busy} type="submit">Confirm action</button><button className="btn" type="button" disabled={sending} onClick={()=>{setPending(null);setPassword('');}}>Cancel</button>
    </form></section>}
  </div>;
}
