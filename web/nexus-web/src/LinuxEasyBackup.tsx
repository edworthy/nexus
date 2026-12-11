import { useState } from 'react';
import type { UrBackupClientsReply, UrBackupStatus } from './api';
import LinuxClientSetup from './LinuxClientSetup';
import LinuxClientDownload from './LinuxClientDownload';
import {linuxSetupCommand, linuxSetupReadiness, type LinuxFolderPreset} from './linuxEasyBackup';

type Client = UrBackupClientsReply['clients'][number];

type Props = {
  server: UrBackupStatus | null;
  clients: UrBackupClientsReply | null;
  client: Client | null;
};

const descriptions = {
  server_unavailable: 'UrBackup service has not been confirmed running on Nexus. Check the service and backup destination on your server.',
  read_status: 'Read a fresh client list from the running UrBackup server.',
  select_client: 'Select the Linux computer from the observed client list.',
  client_offline: 'The selected computer is reported offline. Check LAN discovery and the client service.',
  connected_unverified: 'UrBackup reports the selected computer online. The first backup and schedule are still unverified.',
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
  const clientSummary = !snapshotFresh ? 'Not confirmed' :
    client?.online===true ? 'Online (reported)' :
    client ? 'Offline (reported)' : 'Not selected';
  const backupSummary = snapshotFresh&&client?.last_file_backup_epoch
    ? 'Timestamp reported' : 'Not confirmed';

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
    <h4>Linux backup setup</h4>
    <p className="small-muted">
      Start with one small test folder. UrBackup manages later backups once
      its server, client and schedule are ready.
    </p>
    <LinuxClientDownload/>
    <p className="small-muted">
      <strong>Linux computer:</strong> {clientSummary}
      {' · '}<strong>Last backup:</strong> {backupSummary}
    </p>
    <div className="notice" role="status" aria-live="polite">
      <div><strong>Next step:</strong> {descriptions[state]}</div>
    </div>
    <div className="notice" aria-label="Key-free local network setup">
      <div>
        <strong>Same subnet? No client authentication key is needed.</strong>
        <p>UrBackup discovers a running client automatically. Start the UrBackup
          service on Nexus, keep both computers on the same subnet, wait
          about a minute, then refresh the client list.</p>
      </div>
    </div>
    <p className="small-muted">Recommended first folder: a disposable test folder.
      Run this one-time command on the Linux computer. Review the administrator
      password prompt; skip the command if the folder is already listed.</p>
    <pre><code>{setupCommand}</code></pre>
    <button type="button" className="btn btn-secondary"
      onClick={()=>void copyCommand()}>Copy {preset==='test'?'test-folder':'folder'} command</button>
    {copyState==='copied'&&<p role="status">Command copied. Paste it into a terminal on your Linux computer and review the sudo prompt.</p>}
    {copyState==='failed'&&<p role="alert">Clipboard unavailable. Select and copy the visible command manually.</p>}
    <details>
      <summary>Use a different folder</summary>
      <label htmlFor="linux-easy-folder">Folder to protect</label>
      <select id="linux-easy-folder" value={preset}
        onChange={event=>{
          const next=event.target.value;
          if(next==='test'||next==='documents'||next==='pictures'){
            setPreset(next);setCopyState('idle');
          }
        }}>
        <option value="test">Disposable test folder (recommended first)</option>
        <option value="documents">My Documents folder</option>
        <option value="pictures">My Pictures folder</option>
      </select>
      <p className="small-muted">The command above updates when you choose a different folder.
        Only choose Documents or Pictures after the disposable test has worked.</p>
    </details>
    <details>
      <summary>Need an Internet-client key or cannot find the computer?</summary>
      <p className="small-muted">A client authentication key is only for UrBackup Internet mode.
        Start the UrBackup server first, then open its web administration page and choose
        <strong> Status → Add new client → Internet client</strong>. UrBackup generates
        the client name and key there; Nexus does not generate it. For another subnet
        or VPN, try the server's <strong>Status → Add new client → Discover via
        IP/hostname hint</strong> first.</p>
      <p className="small-muted">{serviceActive
        ? 'The UrBackup service and web port are reported reachable, but the key is only created when you add an Internet client in UrBackup.'
        : 'The current server observation does not confirm that UrBackup is running. Start or repair the service before expecting its Internet-client key screen to work.'}</p>
      <p className="small-muted">If a client reports <code>servers: []</code>, check that
        the server is running and both computers can communicate on a trusted LAN.
        For Internet mode, use the configured client port (default TCP <code>55415</code>).
        Never expose discovery ports publicly.</p>
    </details>
    <details>
      <summary>Advanced Linux setup and restore checks</summary>
      <LinuxClientSetup/>
    </details>
  </section>;
}
