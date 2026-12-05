import { useEffect, useState } from 'react';
import { api, type HardwareReport, type SetupAction } from './api';

type Props = {busy:boolean;prepare:(action:SetupAction,args:Record<string,string|number>,description:string)=>void};
const value = (v:string|number|null|undefined) => v===null||v===undefined?'Not observed':String(v);
const flag = (v:boolean|null|undefined) => v===true?'Yes':v===false?'No':'Not observed';
const gib = (v:number|null) => v===null?'Not observed':(v/1073741824).toFixed(2)+' GiB';
const freq = (v:number|null) => v===null?'Not observed':(v/1000000).toFixed(2)+' GHz';
const pct = (v:number|null) => v===null?'Not observed':v+'%';
const label = (name:string) => name.replaceAll('_',' ').replaceAll('-',' ');

export default function HardwarePerformance({busy,prepare}:Props) {
  const [report,setReport]=useState<HardwareReport|null>(null);
  const [error,setError]=useState(false);
  useEffect(()=>{
    let alive=true,inFlight=false;
    async function refresh(){
      if(!alive||inFlight)return;
      inFlight=true;
      try{
        const result=await api.hardwareStatus();
        if(result.ok!==true||result.hardware.actual_benchmark_tested!==false)throw Error('invalid observation');
        if(alive){setReport(result.hardware);setError(false);}
      }catch{
        if(alive){setReport(null);setError(true);}
      }finally{inFlight=false;}
    }
    void refresh();
    const timer=window.setInterval(()=>void refresh(),10000);
    return()=>{alive=false;window.clearInterval(timer);};
  },[]);
  if(!report)return <section className="tile"><h3>Hardware &amp; performance</h3>
    <p>{error?'Hardware observations unavailable.':'Reading hardware and supported settings…'}</p>
    <p>Local diagnostics: <code>sudo nexus-hardware status</code></p></section>;
  const perf=report.performance;
  const native=perf.os_profiles;
  const governors=[...new Set(perf.policies.map(p=>p.governor||'Unknown'))];
  const drivers=[...new Set(perf.policies.map(p=>p.driver||'Unknown'))];
  const current=native.available.find(p=>p.name===native.active);
  return <div className="content-stack">
    <section className="tile">
      <span className="eyebrow">OBSERVED HARDWARE</span><h3>{report.performance.cpu.model||'Processor not identified'}</h3>
      <p>{value(report.firmware.manufacturer)} · {value(report.firmware.product)}</p>
      <p>Logical CPUs: <strong>{value(perf.cpu.logical_cpus)}</strong> · CPU driver: <strong>{drivers.join(', ')||'Not observed'}</strong></p>
      <p>Current governor: <strong>{governors.join(', ')||'Not observed'}</strong> · Native profile: <strong>{native.active?label(native.active):'Unavailable'}</strong></p>
      <p>Kernel: {report.kernel}</p>
    </section>
    <section className="tile"><h3>Operating system power profile</h3>
      {native.state!=='available'?<p>Native power profile service is unavailable or its state could not be observed. Nexus does not install or start another power manager automatically.</p>:<>
        <div className="setup-network-list">
          {native.available.map(p=><div key={p.name}><strong>{label(p.name)}{p.name===native.active?' · Active':''}</strong>
            <span>{Object.entries(p.drivers).map(([k,v])=>k+': '+v).join(' · ')||'Driver not observed'}</span>
            {p.degraded&&p.degraded!=='no'&&<span>Performance degraded: {p.degraded}</span>}
            <button className="btn" disabled={busy||p.name===native.active} onClick={()=>prepare('hardware-profile',{value:p.name},'Request the advertised operating system power profile '+p.name+' through its existing daemon. This does not change BIOS settings or override thermal protection.')}>Select {label(p.name)}</button>
          </div>)}
        </div>
        {!native.available.some(p=>p.name==='performance')&&<p className="small-muted">The native Performance profile is not advertised. {native.placeholder_only?'Only a placeholder backend was observed.':'Firmware or the current CPU driver may not support it.'} Check the separate kernel governor controls below.</p>}
        {current?.degraded&&current.degraded!=='no'&&<p role="status">The native profile reports reduced performance: {current.degraded}.</p>}
      </>}
    </section>
    <section className="tile"><h3>CPU scaling governor</h3>
      <p>AMD P-state: {value(perf.cpu.amd_pstate)} · Intel P-state: {value(perf.cpu.intel_pstate)} · Global CPU boost: {flag(perf.cpu.boost)} · Intel turbo: {flag(perf.cpu.intel_turbo)}</p>
      {perf.governor_options.length>0?<>
        <p>Available across all observed policies. This is a runtime setting, not a GNOME or firmware profile.</p>
        <div className="setup-network-list">{perf.governor_options.map(g=><button key={g} className="btn" disabled={busy||governors.length===1&&governors[0]===g} onClick={()=>prepare('hardware-governor',{value:g},'Set '+g+' on every observed compatible legacy ACPI CPU policy, verifying each write and attempting rollback on failure. This is runtime-only and may increase heat and power draw. No limits, boost, firmware or thermal settings are changed.')}>{g}{governors.length===1&&governors[0]===g?' · Active':''}</button>)}</div>
      </>:<p className="small-muted">Direct control unavailable: {perf.governor_blocked_reason||'No compatible common governor observed'}. Native profiles may manage the CPU instead.</p>}
      <details><summary>Per-policy clocks, limits and EPP ({perf.policies.length})</summary>
        <div className="setup-network-list">{perf.policies.map(p=><div key={p.policy}><strong>{p.policy} · CPUs {value(p.cpus)}</strong>
          <span>Driver: {value(p.driver)} · Governor: {value(p.governor)}</span>
          <span>Reported scaling frequency: {freq(p.current_khz)} · Hardware reading: {freq(p.hardware_khz)}</span>
          <span>Configured limits: {freq(p.min_khz)} – {freq(p.max_khz)} · Hardware limits: {freq(p.hardware_min_khz)} – {freq(p.hardware_max_khz)}</span>
          <span>Advertised governors: {p.available.join(', ')||'Not observed'}</span>
          <span>Energy performance preference: {value(p.epp)} · Available: {p.epp_available.join(', ')||'Not observed'} · Policy boost: {flag(p.boost)}</span>
        </div>)}</div>
      </details>
      {perf.policies_truncated&&<p>Policy list capped; direct governor changes are disabled.</p>}
      <p className="small-muted">Changing a governor does not guarantee a fixed clock, maximum boost, or measured performance. Limits, EPP and boost are read-only here. Runtime governor changes are not reapplied on reboot.</p>
    </section>
    <section className="tile"><h3>System firmware &amp; platform</h3>
      {Object.entries(report.firmware).map(([name,v])=><p key={name}>{label(name)}: <strong>{value(v)}</strong></p>)}
      {report.platform.length===0?<p>Firmware platform profile not exposed.</p>:report.platform.map((p,i)=><p key={i}>{p.device}: <strong>{value(p.current)}</strong> · Choices: {p.available.join(', ')||'Not observed'}</p>)}
      <p className="small-muted">Firmware settings are observed, not altered.</p>
    </section>
    <section className="tile"><h3>Memory</h3>
      <p>RAM total: <strong>{gib(report.memory.total_bytes)}</strong> · Available: {gib(report.memory.available_bytes)}</p>
      <p>Swap total: {gib(report.memory.swap_total_bytes)} · Free: {gib(report.memory.swap_free_bytes)}</p>
    </section>
    <section className="tile"><h3>Temperatures &amp; fan speeds</h3>
      {report.sensors.length===0?<p>No readable hwmon temperature or fan sensors.</p>:<div className="setup-network-list">{report.sensors.map((s,i)=><div key={i}><strong>{s.device} · {s.label}</strong><span>{s.kind==='temp'?s.value.toFixed(1)+' °C':s.value+' RPM'}</span></div>)}</div>}
      {report.sensors_truncated&&<p>Additional sensor readings omitted.</p>}
      <p className="small-muted">Sensor values are live observations, not safety limits. Fan curves and thermal limits remain firmware/kernel controlled.</p>
    </section>
    <section className="tile"><h3>Graphics</h3>
      {report.graphics.length===0?<p>No DRM graphics device observed.</p>:<div className="setup-network-list">{report.graphics.map(g=><div key={g.device}><strong>{g.device} · {value(g.driver)}</strong>
        <span>PCI vendor/device: {value(g.vendor_id)} / {value(g.device_id)} · Busy: {pct(g.busy_percent)}</span>
        <span>Reported VRAM: {gib(g.reported_vram_bytes)} · Used: {gib(g.reported_vram_used_bytes)}</span><span>Power level: {value(g.power_level)}</span>
      </div>)}</div>}
      <p className="small-muted">Reported VRAM is driver-specific, especially for integrated graphics. No GPU tuning is performed.</p>
    </section>
    <section className="tile"><h3>Storage hardware</h3>
      {report.storage.length===0?<p>No supported block device observed.</p>:<div className="setup-network-list">{report.storage.map(d=><div key={d.device}><strong>{d.device} · {value(d.model)}</strong><span>Capacity: {gib(d.size_bytes)} · Rotational: {flag(d.rotational)} · Read-only: {flag(d.readonly)}</span><span>Scheduler: {value(d.scheduler)}</span></div>)}</div>}
      <p>Use the existing Disks and Storage review pages for SMART and filesystem details. No drive settings are modified here.</p>
    </section>
    <section className="tile"><h3>Physical network adapters</h3>
      {report.network.length===0?<p>No physical network adapter observed.</p>:<div className="setup-network-list">{report.network.map(n=><div key={n.device}><strong>{n.device} · {value(n.driver)}</strong><span>State: {value(n.state)} · Carrier: {flag(n.carrier)} · Link: {n.speed_mbps===null?'Not observed':n.speed_mbps+' Mbps'} · Duplex: {value(n.duplex)}</span></div>)}</div>}
    </section>
    <section className="tile"><h3>AC &amp; battery power</h3>
      {report.power_sources.length===0?<p>No power_supply devices reported by Linux; this does not prove absence of AC or battery.</p>:<div className="setup-network-list">{report.power_sources.map(s=><div key={s.device}><strong>{s.device} · {value(s.type)}</strong><span>Online: {flag(s.online)} · Status: {value(s.status)} · Capacity: {pct(s.capacity_percent)}</span></div>)}</div>}
    </section>
    <section className="tile"><p>Local inventory: <code>sudo nexus-hardware status</code>. Hardware classes are bounded snapshots of what Linux exposes. No benchmarks, firmware writes or unsupported settings are inferred.</p></section>
  </div>;
}
