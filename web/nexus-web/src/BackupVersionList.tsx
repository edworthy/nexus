import {useEffect,useRef,useState,type FormEvent} from 'react';
import {api,ApiError,type UrBackupClientsReply,
  type UrBackupFileVersionsReply} from './api';
import {parseSelectedFileVersions,readableVersionLabel} from './backupVersions';

type Client=UrBackupClientsReply['clients'][number];
type Version=UrBackupFileVersionsReply['file_versions'][number];
type Props={client:Client|null;csrf:string;serviceObserved:boolean;
  onSelectVersion:(version:Version)=>void;onClearVersion?:()=>void};

export default function BackupVersionList(
  {client,csrf,serviceObserved,onSelectVersion,onClearVersion}:Props){
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [versions,setVersions]=useState<UrBackupFileVersionsReply|null>(null);
  const [selectedId,setSelectedId]=useState<number|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const sequence=useRef(0);
  useEffect(()=>{
    sequence.current++;
    setVersions(null);setSelectedId(null);setPassword('');setError('');
    setBusy(false);
    return ()=>{sequence.current++;};
  },[client?.id,client?.name,serviceObserved]);

  async function readVersions(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!client||!serviceObserved||busy||!username.trim()||!password)return;
    const requestId=++sequence.current;
    const once=password;
    const clientId=client.id, clientName=client.name;
    setPassword('');setError('');setVersions(null);setSelectedId(null);setBusy(true);
    onClearVersion?.();
    try{
      const reply:unknown=await api.urbackupFileVersions(
        csrf,username,once,clientId,clientName);
      if(sequence.current!==requestId)return;
      const validated=parseSelectedFileVersions(reply,clientId,clientName);
      if(!validated)throw new Error('Unverified provider reply');
      setVersions(validated);
    }catch(cause){
      if(sequence.current!==requestId)return;
      setError(cause instanceof ApiError && cause.status===403
        ? 'UrBackup login denied. Use a dedicated account with status and browse_backups permission for this computer.'
        : 'Backup versions unavailable or unverified. No empty inventory or valid backup is inferred.');
    }finally{
      if(sequence.current===requestId)setBusy(false);
    }
  }

  return <section className="content-stack" aria-label="Client file backup versions">
    <h4>Find backup versions in Nexus</h4>
    <p className="small-muted">Read the real file-backup IDs, dates, sizes and types that UrBackup reports for the selected computer. Use a restricted UrBackup account with <code>status</code> and <code>browse_backups</code> permission for this client. One-time login; no saved password, file paths, downloads or restore operations.</p>
    <form onSubmit={event=>void readVersions(event)} aria-label="Read client backup versions">
      <label htmlFor="version-reader-account">UrBackup version-reader account</label>
      <input id="version-reader-account" value={username} autoComplete="off"
        maxLength={64} required onChange={event=>setUsername(event.target.value)}/>
      <label htmlFor="version-reader-password">Version-reader password (one-time)</label>
      <input id="version-reader-password" value={password} type="password"
        autoComplete="off" required onChange={event=>setPassword(event.target.value)}/>
      <button className="btn btn-secondary" type="submit"
        disabled={!client||!serviceObserved||busy||!username.trim()||!password}>
        {busy?'Reading UrBackup…':'Read backup versions'}
      </button>
    </form>
    {!client&&<p className="small-muted">Choose a computer above to read its backup versions.</p>}
    {!serviceObserved&&<p className="small-muted">UrBackup server service not verified. Version lookup is unavailable.</p>}
    {error&&<p role="alert">{error}</p>}
    {versions&&<div role="region" aria-label="Observed file backup versions">
      <p role="status">{versions.returned_count===0
        ? 'UrBackup returned no file-backup versions for this computer. This is not proof of a successful backup.'
        : 'UrBackup returned '+versions.returned_count+' recent file-backup version(s) for '+versions.client_name+'. These are provider-reported metadata, not verified restores.'}</p>
      {versions.limited_to_recent_50&&<p className="small-muted">Showing only the 50 most recent versions from {versions.provider_record_count} records. Older versions may be available in UrBackup's own browser.</p>}
      <div className="activity-list">
        {versions.file_versions.map(version=><div key={version.backup_id}
          className="activity-row">
          <div>
            <strong>{readableVersionLabel(version)}</strong>
            <small>{new Date(version.backuptime_epoch*1000).toLocaleString('en-GB')}
              {' · '}{version.kind==='full_file'?'Full file':'Incremental file'}
              {' · '}{version.size_bytes===null?'Size unavailable':
              (version.size_bytes/1048576).toFixed(1)+' MiB'}
              {version.archived?' · Archived':''}
              {version.delete_pending?' · Pending deletion':''}</small>
            <small>Version ID and timestamp are provider reported. File availability and restore integrity are not verified.</small>
          </div>
          <button type="button" className="btn btn-secondary"
            disabled={version.delete_pending}
            onClick={()=>{
              if(Math.abs(Math.floor(Date.now()/1000)-versions.observed_epoch)>300){
                setError('Version list is stale. Read current versions before selecting.');
                setVersions(null);setSelectedId(null);onClearVersion?.();
                return;
              }
              setSelectedId(version.backup_id);
              onSelectVersion(version);
            }}>
            {selectedId===version.backup_id?'Version selected':'Select version'}
          </button>
        </div>)}
      </div>
      {selectedId!==null&&<p role="status">Selected UrBackup backup ID {selectedId}.
        Use this ID in the authenticated UrBackup browser to download your file.
        This selection does not start a restore.</p>}
    </div>}
  </section>;
}
