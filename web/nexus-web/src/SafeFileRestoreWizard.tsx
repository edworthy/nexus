import {useEffect,useMemo,useState} from 'react';
import type {UrBackupClientsReply} from './api';
import {safeRestorePlan,verifiedUrBackupLink} from './safeFileRestore';
import BackupVersionList from './BackupVersionList';

type Client=UrBackupClientsReply['clients'][number];
type Props={client:Client|null;platform:'linux'|'windows';serviceObserved:boolean;csrf:string};

export default function SafeFileRestoreWizard({client,platform,serviceObserved,csrf}:Props){
  const [serverUrl,setServerUrl]=useState('');
  const [approvedSite,setApprovedSite]=useState(false);
  const [version,setVersion]=useState('');
  const [providerSelectedId,setProviderSelectedId]=useState<number|null>(null);
  const [file,setFile]=useState('');
  const [approvedCopy,setApprovedCopy]=useState(false);
  const destination='New separate folder; existing files may not be overwritten';
  useEffect(()=>{
    setServerUrl('');setApprovedSite(false);setVersion('');setProviderSelectedId(null);
    setFile('');setApprovedCopy(false);
  },[client?.id,client?.name,platform]);
  const browseLink=useMemo(()=>verifiedUrBackupLink(serverUrl),[serverUrl]);
  const plan=useMemo(()=>client?safeRestorePlan(client.name,version,file):null,
                     [client,version,file]);

  return <section className="backup-review content-stack" aria-label="Safe file restore">
    <h3>Restore a file safely</h3>
    <p className="small-muted">Recover a previous file version without replacing the original. The Nexus console does not request or proxy your backup files: select the version in UrBackup's authenticated restore browser, download it, then recover to a separate folder.</p>
    <p><strong>1 · Choose the source computer:</strong> {client?.name||'Select a computer in the client list above'}</p>
    {!serviceObserved&&<p className="small-muted">Nexus has not verified the local UrBackup service. Restore browsing may be unavailable until the server is running.</p>}
    <label htmlFor="restore-official-url">UrBackup restore web address (HTTPS)</label>
    <input id="restore-official-url" type="url" value={serverUrl}
      placeholder="https://backups.example.net/urbackup/"
      autoComplete="off" spellCheck={false} maxLength={512}
      onChange={event=>{setServerUrl(event.target.value);setApprovedSite(false);setVersion('');setProviderSelectedId(null);setFile('');setApprovedCopy(false);}}/>
    <p className="small-muted">Enter the actual UrBackup web interface URL supplied by your administrator, not the Nexus console address. Use a working HTTPS reverse proxy if UrBackup is exposed remotely; default HTTP port 55414 is not encrypted. Do not include credentials or session tokens in the URL. The address is kept only in this tab.</p>
    <label>
      <input type="checkbox" checked={approvedSite}
        disabled={!client||!browseLink}
        onChange={event=>setApprovedSite(event.target.checked)}/>
      I have checked that this HTTPS address belongs to my own UrBackup server.
    </label>
    {client&&approvedSite&&browseLink?
      <p><a href={browseLink} target="_blank" rel="noopener noreferrer">
        Open UrBackup to choose a file backup and version
      </a></p>:
      <p className="small-muted">Choose a computer, enter a valid HTTPS UrBackup address and approve it to open the restore browser.</p>}
    <BackupVersionList key={client?.id??0} client={client} csrf={csrf}
      serviceObserved={serviceObserved} onClearVersion={()=>{
        setVersion('');setProviderSelectedId(null);setFile('');setApprovedCopy(false);
      }} onSelectVersion={item=>{
        setVersion('Backup '+item.backup_id);
        setProviderSelectedId(item.backup_id);
        setFile('');  // A different backup may contain different files.
        setApprovedCopy(false);
      }}/>
    <p><strong>2 · In UrBackup,</strong> sign in using an account restricted to the intended computer's <code>browse_backups</code> permission. Select that computer, a file-backup version, then an individual file. Use <strong>Download</strong>, not a direct server-to-client Restore action.</p>
    <label htmlFor="restore-backup-version">Backup version shown in UrBackup (operator supplied or selected above)</label>
    <input id="restore-backup-version" value={version} maxLength={80}
      placeholder="For example: 2026-12-05 09:30"
      onChange={event=>{setVersion(event.target.value);setProviderSelectedId(null);setApprovedCopy(false);}}
      disabled={!client||!approvedSite||!browseLink}/>
    <label htmlFor="restore-downloaded-name">Filename downloaded from the selected backup version</label>
    <input id="restore-downloaded-name" value={file} maxLength={255}
      placeholder="For example: report.txt"
      onChange={event=>{setFile(event.target.value);setApprovedCopy(false);}}
      disabled={!client||!approvedSite||!browseLink}/>
    <p><strong>3 · Restore into a new folder.</strong> {platform==='linux'?
      'Open Nexus Linux Client → Safe file recovery. Choose the downloaded file and a different, existing home subfolder. Approve the no-overwrite copy; it supports a single file up to 512 MiB.':
      'In your browser Save As dialogue, choose a different, new folder. Do not save over the original or use a direct restore-to-client operation.'}</p>
    {plan&&approvedSite&&browseLink&&<div role="region" aria-label="Reviewed recovery plan">
      <p><strong>Recovery plan (not independently authenticated):</strong> {plan.selectedClient}</p>
      <p>Backup version: <code>{plan.backupVersionLabel}</code></p>
      <p>Version source: {providerSelectedId===null?'Entered manually (unverified)':'UrBackup provider-reported version '+providerSelectedId+' (file content unverified)'}</p>
      <p>Filename: <code>{plan.downloadedFilename}</code></p>
      <p>Destination protection: {destination}</p>
      <label>
        <input type="checkbox" checked={approvedCopy}
          onChange={event=>setApprovedCopy(event.target.checked)}/>
        I checked the chosen backup version and will restore only to a separate folder with no overwrite.
      </label>
      {approvedCopy&&<p role="status">Recovery plan reviewed. Download the file in UrBackup and use the local no-overwrite copy process. No restore has been executed from this browser.</p>}
    </div>}
    <p><strong>4 · Verify the recovered file.</strong> Use **Compare SHA-256** below to check a trusted original or known-good copy against the recovered file, when available. A matching hash proves matching bytes of two selected files, not that UrBackup supplied the correct backup version.</p>
    <p className="small-muted">{providerSelectedId===null
      ? 'When entered manually, the version and filename have not been fetched from UrBackup.'
      : 'The selected version ID and date came from the authenticated UrBackup metadata API, but availability and integrity are unverified.'}
      {' '}The filename is operator supplied. Nexus does not browse file contents or download backups, and never silently overwrites client files. Restore integrity remains unverified until separately tested.</p>
  </section>;
}
