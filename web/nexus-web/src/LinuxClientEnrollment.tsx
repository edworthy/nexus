import { useEffect, useState, type FormEvent } from 'react';
import { api, ApiError, type UrBackupLinuxEnrollment } from './api';

const CONFIRMATION = 'CREATE ONE-TIME LINUX SETUP';

function makeSetupCode(reply: UrBackupLinuxEnrollment): string {
  const value = {
    schema: 1,
    nexus_url: reply.nexus_url,
    tls_fingerprint: reply.tls_fingerprint,
    token: reply.token,
    client_name: reply.client_name,
    urbackup_server: reply.urbackup_server,
    urbackup_port: reply.urbackup_port,
    expires_epoch: reply.expires_epoch,
  };
  const bytes = new TextEncoder().encode(JSON.stringify(value));
  const binary = Array.from(bytes, byte => String.fromCharCode(byte)).join('');
  return `NEXUS-SETUP-1:${btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')}`;
}

function validReply(reply: UrBackupLinuxEnrollment): boolean {
  return reply?.api_version === 'v1' &&
    reply.source === 'nexus_one_time_urbackup_enrollment' &&
    /^[A-Za-z0-9_-]{43}$/.test(reply.token) &&
    /^https:\/\//.test(reply.nexus_url) &&
    /^(?:[A-Fa-f0-9]{2}:){31}[A-Fa-f0-9]{2}$/.test(reply.tls_fingerprint) &&
    /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(reply.client_name) &&
    typeof reply.urbackup_server === 'string' && reply.urbackup_server.length > 0 &&
    Number.isInteger(reply.urbackup_port) && reply.urbackup_port >= 1024 &&
    Number.isInteger(reply.expires_epoch) && reply.expires_epoch > Math.floor(Date.now() / 1000);
}

export default function LinuxClientEnrollment({csrf,serverActive}:{csrf:string;serverActive:boolean}) {
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [clientName,setClientName]=useState('');
  const [server,setServer]=useState('');
  const [port,setPort]=useState('55415');
  const [currentPassword,setCurrentPassword]=useState('');
  const [confirmation,setConfirmation]=useState('');
  const [working,setWorking]=useState(false);
  const [code,setCode]=useState<string|null>(null);
  const [expires,setExpires]=useState<number|null>(null);
  const [message,setMessage]=useState<string|null>(null);
  const [copied,setCopied]=useState(false);

  useEffect(()=>{
    if(!expires)return;
    const timer=window.setTimeout(()=>{setCode(null);setExpires(null);setCopied(false);},
      Math.max(0,expires*1000-Date.now()));
    return()=>window.clearTimeout(timer);
  },[expires]);

  async function createCode(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if(!serverActive||working||confirmation!==CONFIRMATION)return;
    const oneTimePassword=password;
    const ownerPassword=currentPassword;
    setPassword('');
    setCurrentPassword('');
    setCode(null);setExpires(null);setCopied(false);setMessage(null);setWorking(true);
    try{
      const reply=await api.urbackupCreateLinuxEnrollment(csrf,{
        username,password:oneTimePassword,client_name:clientName.trim(),
        urbackup_server:server.trim(),urbackup_port:Number(port),
        current_password:ownerPassword,confirmation,
      });
      if(!validReply(reply))throw new Error('Nexus returned unexpected setup details.');
      setCode(makeSetupCode(reply));
      setExpires(reply.expires_epoch);
      setMessage('Code created. It expires in 10 minutes and can be redeemed once.');
      setConfirmation('');
    }catch(error){
      const code=(error as ApiError)?.code;
      setMessage(code==='urbackup_login_denied'?
        'UrBackup rejected the account or it does not have permission to add clients.':
        code==='direct_https_identity_unavailable'?
          'Open the Nexus console through its direct HTTPS address on your LAN or VPN, then try again. Cloudflare Access is not supported for this enrollment step.':
        code==='urbackup_local_service_unverified'?
          'The UrBackup server is not confirmed running. Check it in this screen, then retry.':
        code==='owner_reauthentication_required'?
          'The Nexus owner password was not accepted. Re-enter it and retry.':
        error instanceof ApiError?
          'Could not create setup code. Check the UrBackup account, server address and service status.':
          error instanceof Error?error.message:'Could not create setup code.');
    }finally{setWorking(false);}
  }

  async function copyCode() {
    if(!code)return;
    try{await navigator.clipboard.writeText(code);setCopied(true);}
    catch{setMessage('Clipboard access failed. Select and copy the code manually.');}
  }

  return <details className="backup-review">
    <summary>Set up a Linux computer over VPN or another subnet</summary>
    <div className="content-stack">
      <p className="small-muted">Creates one UrBackup Internet client only after you paste the code into Nexus Linux Client and approve the change on that computer. The code is valid for 10 minutes and one use. Use direct private HTTPS on your LAN or VPN; Cloudflare Access is not supported here.</p>
      {!serverActive&&<p role="status" className="notice">UrBackup must be installed and running before you can create a setup code.</p>}
      <form className="field-form narrow-form" onSubmit={event=>void createCode(event)}>
        <label htmlFor="linux-enrollment-ub-user">UrBackup account with permission to add clients</label>
        <input id="linux-enrollment-ub-user" autoComplete="off" required maxLength={64} value={username} onChange={event=>setUsername(event.target.value)}/>
        <label htmlFor="linux-enrollment-ub-password">UrBackup password (used once)</label>
        <input id="linux-enrollment-ub-password" type="password" autoComplete="new-password" required value={password} onChange={event=>setPassword(event.target.value)}/>
        <label htmlFor="linux-enrollment-name">New Linux computer name</label>
        <input id="linux-enrollment-name" autoComplete="off" required maxLength={64} pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,63}" value={clientName} onChange={event=>setClientName(event.target.value)} placeholder="edworthy-laptop"/>
        <label htmlFor="linux-enrollment-server">UrBackup server hostname or IP reachable from the VPN</label>
        <input id="linux-enrollment-server" autoComplete="off" required maxLength={253} value={server} onChange={event=>setServer(event.target.value)} placeholder="192.168.100.161 or backup.example.net"/>
        <label htmlFor="linux-enrollment-port">UrBackup client port</label>
        <input id="linux-enrollment-port" type="number" min="1024" max="65535" required value={port} onChange={event=>setPort(event.target.value)}/>
        <label htmlFor="linux-enrollment-owner-password">Current Nexus owner password</label>
        <input id="linux-enrollment-owner-password" type="password" autoComplete="current-password" required value={currentPassword} onChange={event=>setCurrentPassword(event.target.value)}/>
        <label htmlFor="linux-enrollment-confirmation">Type <code>{CONFIRMATION}</code> to authorize creating one setup code</label>
        <input id="linux-enrollment-confirmation" autoComplete="off" required value={confirmation} onChange={event=>setConfirmation(event.target.value)}/>
        <button type="submit" className="btn btn-primary" disabled={!serverActive||working||confirmation!==CONFIRMATION}>
          {working?'Creating one-time code…':'Create one-time setup code'}
        </button>
      </form>
      {message&&<p role="status">{message}</p>}
      {code&&<div className="content-stack">
        <label htmlFor="linux-enrollment-code">One-time setup code · share only with the computer you are setting up</label>
        <textarea id="linux-enrollment-code" readOnly rows={4} value={code} onFocus={event=>event.currentTarget.select()}/>
        <button type="button" className="btn btn-secondary" onClick={()=>void copyCode()}>{copied?'Copied':'Copy setup code'}</button>
        <p className="small-muted">This code is a temporary bearer credential. It is not saved by Nexus, and will stop working after redemption or expiry. If it is lost or setup fails, create a new code.</p>
      </div>}
    </div>
  </details>;
}
