import { useState } from 'react';
import type { UrBackupClientsReply, UrBackupStatus } from './api';
import LinuxClientSetup from './LinuxClientSetup';
import {linuxSetupCommand, linuxSetupReadiness, type LinuxFolderPreset} from './linuxEasyBackup';

type Client = UrBackupClientsReply['clients'][number];

type Props = {
  server: UrBackupStatus | null;
  clients: UrBackupClientsReply | null;
  client: Client | null;
};

const descriptions = {
  server_unavailable: 'UrBackup service has not been confirmed running on Nexus. Check the service and backup destination on your server.',
  read_status: 'Read the client list above with a one-time UrBackup status account. No Linux computer has been verified.',
  select_client: 'Choose the Linux computer you administer from the observed client list. Nexus cannot identify its operating system automatically.',
  client_offline: 'The selected computer is reported offline. Fix LAN discovery before attempting backups.',
  connected_unverified: 'UrBackup reports the selected client online. The first backup and automatic schedule remain unverified.',
  backup_reported: 'UrBackup reports a file-backup timestamp. Check history and restore a disposable file before relying on it.',
};

export default function LinuxEasyBackup({server,clients,client}:Props) {
  const [preset,setPreset] = useState<LinuxFolderPreset>('test');
  const [copyState,setCopyState] = useState<'idle'|'copied'|'failed'>('idle');
  const serviceActive = server?.package_status==='installed' &&
    server?.service_status==='active' &&
    server?.local_web_port?.status==='reachable_unverified';
  const ageSeconds = clients===null ? null :
    Math.floor(Date.now()/1000)-clients.observed_epoch;
  const snapshotFresh = ageSeconds!==null && Number.isFinite(ageSeconds) &&
    ageSeconds>=-300 && ageSeconds<=1800;
  const state = linuxSetupReadiness({
    serverInstalled:server?.package_status==='installed',
    serviceActive,clientListRead:snapshotFresh,
    clientSelected:client!==null,clientOnline:client?.online===true,
    fileBackupEpoch:client?.last_file_backup_epoch??null,
  });
  const setupCommand = linuxSetupCommand(preset);

  async function copyCommand() {
    setCopyState('idle');
    try{
      await navigator.clipboard.writeText(setupCommand);
      setCopyState('copied');
    }catch{
      setCopyState('failed');
    }
  }

  return <section aria-label="Easy Linux backup setup" className="content-stack">
    <h4>Easy Linux backup setup</h4>
    <p className="small-muted">
      Set up once, then let UrBackup handle recurring backups. Nexus doesn't
      install software on your Linux PC or silently change its folders,
      permissions or schedule. Start with one small test directory.
    </p>
    <div className="settings-grid" aria-label="Linux backup setup progress">
      <div><small>1 · Client folder</small><strong>Configure once on Linux</strong></div>
      <div><small>2 · Server connection</small><strong>{snapshotFresh&&client?.online===true?'Online (reported)':'Not confirmed'}</strong></div>
      <div><small>3 · Automatic backups</small><strong>Server-managed · not verified</strong></div>
      <div><small>Last backup</small><strong>{snapshotFresh&&client?.last_file_backup_epoch
        ? 'Provider timestamp available':'Not confirmed'}</strong></div>
    </div>
    <p role="status"><strong>Next step:</strong> {descriptions[state]}</p>
    <label htmlFor="linux-easy-folder">What would you like to protect?</label>
    <select id="linux-easy-folder" value={preset}
      onChange={event=>{
        const next=event.target.value;
        if(next==='test'||next==='documents'||next==='pictures'){
          setPreset(next);setCopyState('idle');
        }
      }}>
      <option value="test">Test folder (recommended first)</option>
      <option value="documents">My Documents folder</option>
      <option value="pictures">My Pictures folder</option>
    </select>
    <p className="small-muted">On the Linux computer, use this <strong>one-time</strong>
      command. The client asks for your administrator password only to change
      its backup-folder list. If <code>urbackupclientctl list-backupdirs</code>
      already lists your chosen folder, skip this step.</p>
    <pre><code>{setupCommand}</code></pre>
    <button type="button" className="btn btn-secondary"
      onClick={()=>void copyCommand()}>Copy one-time setup command</button>
    {copyState==='copied'&&<p role="status">Command copied. Paste it into a terminal on your Linux computer and review the sudo prompt.</p>}
    {copyState==='failed'&&<p role="alert">Clipboard unavailable. Select and copy the visible command manually.</p>}
    <div className="notice" aria-label="Linux client discovery help">
      <div>
        <strong>Client says <code>servers: []</code>?</strong>
        <p>That means no backup server is currently reported by the client.
          The Internet mode field <code>no_server</code> alone does not prove
          LAN failure. First check that the UrBackup server is running and
          both machines can communicate on a trusted LAN.</p>
        <p>If the server is on another subnet or VLAN, open the UrBackup
          server's own <strong>Status → Add new client →
          Discover via IP/hostname hint</strong> and enter the Linux
          client's private LAN address. Check local firewalls for
          server-to-client UDP 35622 and TCP 35621/35623; do not expose
          these ports publicly. Re-read client status after discovery.</p>
      </div>
    </div>
    <p className="small-muted">Once connected and the server has a real backup
      destination, UrBackup normally starts scheduled file backups using
      its configured policy. Nexus has not checked that policy or repository.
      You can run one explicitly authorised first backup below; regular
      backups do not require repeatedly pressing Start.</p>
    <details>
      <summary>Advanced Linux setup and recovery instructions</summary>
      <LinuxClientSetup/>
    </details>
  </section>;
}
