import { useEffect, useState, type FormEvent } from 'react';
import type { CloudflareTunnelStatus, SetupAction } from './api';

type Prepare = (action:SetupAction,args:Record<string,string|number>,description:string)=>void;

export default function CloudflareTunnelSetup({status,busy,prepare}: {
  status:CloudflareTunnelStatus;busy:boolean;prepare:Prepare;
}) {
  const [hostname,setHostname]=useState(status.hostname||'');
  const [accessConfirmed,setAccessConfirmed]=useState(false);
  useEffect(()=>setHostname(status.hostname||''),[status.hostname]);
  function enable(e:FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const clean=hostname.trim().toLowerCase();
    if(!accessConfirmed||!clean)return;
    prepare('cloudflare-hostname',{hostname:clean,access_confirmed:'true'},
      `Prepare Nexus to accept the protected Cloudflare hostname ${clean} through its loopback-only origin. Cloudflare Access remains operator-managed and Nexus cannot verify its policy.`);
  }
  const connector=status.connector.active==='active'?'Active':
    status.connector.load==='not-found'?'Not installed':'Not active';
  return <>
    <section className="tile">
      <span className="eyebrow">REMOTE ACCESS · CLOUDFLARE</span>
      <h3>Connect remotely without a VPN client</h3>
      <p>Cloudflare Tunnel lets you reach Nexus through a browser from another network. Create a Cloudflare Access sign-in policy first; remote users must pass that check and then sign in to Nexus.</p>
      <div className="notice cloudflare-status">
        <div><strong>Current Nexus origin</strong>
          <p>Hostname: <strong>{status.hostname||'Not configured'}</strong> · Local connector service: <strong>{connector}</strong></p>
          <p>Access protection: <strong>{status.access_required?'Required · operator-confirmed':'Not configured'}</strong> · Cloudflare policy verification: <strong>Not available from Nexus</strong></p>
        </div>
      </div>
      {status.state==='review_required'&&<p role="alert">Nexus found an invalid or unsafe Cloudflare setup file. The remote origin is disabled; inspect the server locally before changing it.</p>}
      <p className="small-muted">The connector status only reports the local <code>cloudflared.service</code>. It does not prove the tunnel is connected, the hostname routes correctly or Cloudflare Access is enabled.</p>
    </section>
    <section className="tile">
      <h3>Set up Cloudflare first</h3>
      <ol className="cloudflare-steps">
        <li><strong>Create a Cloudflare Access application</strong><span>Choose Self-hosted, add the hostname you plan to use and create a restrictive allow policy for your account. Require MFA if available. Do this before publishing the hostname.</span></li>
        <li><strong>Create a named Tunnel and install its connector on Nexus</strong><span>Use the install command Cloudflare provides on the Nexus server. Keep the tunnel token in its system service configuration; do not paste it into this console.</span></li>
        <li><strong>Add the protected public hostname route</strong><span>Route the hostname to <code>http://127.0.0.1:8769</code> and set the origin's HTTP Host Header to <code>127.0.0.1:8769</code>. Enable Cloudflare Access JWT validation / “Protect with Access” for that route.</span></li>
        <li><strong>Prepare Nexus below</strong><span>Enter the same hostname. Nexus will bind the origin only to loopback and allow browser requests from that exact HTTPS origin.</span></li>
      </ol>
      <div className="notice"><div><strong>Keep both sign-in layers</strong><p>Cloudflare Access restricts who can reach the public hostname. The Nexus owner login remains enabled as a second application-level check. Nexus does not store the Cloudflare token or manage your Access account.</p></div></div>
    </section>
    {status.state!=='review_required'&&<section className="tile">
      <h3>{status.hostname?'Update remote hostname':'Enable the Nexus origin'}</h3>
      <form className="field-form narrow-form" onSubmit={enable}>
        <label htmlFor="cloudflare-hostname">Public hostname</label>
        <input id="cloudflare-hostname" type="text" inputMode="url" autoComplete="url" spellCheck={false}
          placeholder="nexus.example.com" value={hostname} onChange={e=>setHostname(e.target.value)} required maxLength={253}/>
        <label className="cloudflare-confirm"><input type="checkbox" checked={accessConfirmed} onChange={e=>setAccessConfirmed(e.target.checked)}/>
          I created the Access application and restrictive policy, enabled Access JWT protection on this hostname, and configured its origin route and Host Header as shown above.</label>
        <button className="btn btn-primary" disabled={busy||!accessConfirmed}>{status.hostname?'Save hostname':'Prepare protected origin'}</button>
      </form>
      {status.hostname&&<div className="notice cloudflare-disable"><div><strong>Turn off the Nexus origin</strong><p>Remove the public hostname route in Cloudflare first. Then disable this listener; the LAN and local HTTPS consoles will remain available.</p>
        <button className="btn" disabled={busy} onClick={()=>prepare('cloudflare-disable',{},'Disable the loopback-only Nexus origin for '+status.hostname+'. Remove the public hostname route in Cloudflare first; this does not change the Cloudflare Tunnel, Access application or connector service.')}>Disable remote origin</button>
      </div></div>}
    </section>}
  </>;
}
