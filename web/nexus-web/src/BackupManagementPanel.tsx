import {useEffect,useState,type FormEvent} from 'react';
import {api,ApiError,type UrBackupClientsReply,type UrBackupStatus,
  type UrBackupManagementInspection,type UrBackupManagementSaved} from './api';

type Client=UrBackupClientsReply['clients'][number];
type Platform='linux'|'windows';
type Schedule='standard'|'daily'|'frequent';
type Retention='keep'|'compact'|'balanced'|'extended';
type Exclusions='keep'|'none'|'temporary'|'developer';
type Props={client:Client|null;platform:Platform;server:UrBackupStatus|null;
  csrf:string;observedEpoch:number|null};

type LocalScope={
  schema:'nexus-local-folder-report-v1';
  source:'urbackupclientctl_list-backupdirs';
  client_name:string;
  observed_epoch:number;
  folders:string[];
};

function parseLocalScope(input:string,client:string):LocalScope|null{
  if(input.length>8192||!input.trim())return null;
  try{
    const obj=JSON.parse(input) as Record<string,unknown>;
    const folders=obj.folders;
    if(obj.schema!=='nexus-local-folder-report-v1'||
      obj.source!=='urbackupclientctl_list-backupdirs'||
      obj.client_name!==client||
      typeof obj.observed_epoch!=='number'||!Number.isFinite(obj.observed_epoch)||
      obj.observed_epoch<Date.now()/1000-300||
      obj.observed_epoch>Date.now()/1000+60||
      !Array.isArray(folders)||folders.length===0||folders.length>32||
      folders.some(folder=>typeof folder!=='string'||folder.length>4096||
        !folder.startsWith('/')||folder.includes('..')||
        /[\n\r\t]/.test(folder)))return null;
    return obj as unknown as LocalScope;
  }catch{return null;}
}

export default function BackupManagementPanel({client,platform,server,csrf,observedEpoch}:Props){
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [inspection,setInspection]=useState<UrBackupManagementInspection|null>(null);
  const [schedule,setSchedule]=useState<Schedule>('standard');
  const [retention,setRetention]=useState<Retention>('keep');
  const [exclusions,setExclusions]=useState<Exclusions>('keep');
  const [approved,setApproved]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [saved,setSaved]=useState<UrBackupManagementSaved|null>(null);
  const [localReport,setLocalReport]=useState('');
  const [localReviewed,setLocalReviewed]=useState(false);

  useEffect(()=>{
    setPassword('');setInspection(null);setApproved(false);
    setLocalReport('');setLocalReviewed(false);setSaved(null);setError('');
    setRetention('keep');setExclusions('keep');setSchedule('standard');
  },[client?.id,client?.name,platform,observedEpoch]);

  const ready=Boolean(client?.online===true&&server?.package_status==='installed'&&
    server.service_status==='active'&&server.local_web_port.status==='reachable_unverified'&&
    observedEpoch!==null&&observedEpoch<=Date.now()/1000+300&&
    Date.now()/1000-(observedEpoch??0)<=300);
  const scope=platform==='linux'&&client?parseLocalScope(localReport,client.name):null;
  const reviewed=Boolean(scope&&localReviewed);
  const revisionFresh=Boolean(inspection?.client_id===client?.id&&
    inspection?.client_name===client?.name&&inspection?.client_os===platform&&
    Date.now()/1000-(inspection?.observed_epoch??0)<=300);
  const canWrite=Boolean(ready&&revisionFresh&&approved&&password&&username.trim()&&!busy);
  const confirm=platform==='linux'?'MANAGE LINUX FILE BACKUPS':'MANAGE WINDOWS FILE BACKUPS';

  async function inspect(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!ready||!client||busy||!password)return;
    const once=password;
    setPassword('');setInspection(null);setApproved(false);setSaved(null);setError('');setBusy(true);
    try{
      const reply=await api.urbackupInspectManagement(csrf,username,once,
        client.id,client.name,platform);
      if(reply?.api_version!=='v1'||reply.source!=='urbackup_selected_client_settings'||
        reply.scope!=='one_selected_client_file_policy'||reply.data_simulated!==false||
        reply.client_id!==client.id||reply.client_name!==client.name||
        reply.client_os!==platform||!(/^[0-9a-f]{64}$/.test(reply.revision))||
        reply.effective_client_folders_verified!==false||
        reply.backup_completed!==false||reply.restore_verified!==false||
        reply.credentials_stored!==false||
        !Number.isFinite(reply.retention_max_counts.incremental)||
        !Number.isFinite(reply.retention_max_counts.full))throw new Error('Invalid policy review');
      setInspection(reply);
    }catch(cause){
      setError(cause instanceof ApiError&&cause.status===403
        ?'UrBackup denied the restricted account. Check status, settings and client_settings permissions.'
        :'Policy review unavailable. No settings were changed.');
    }finally{setBusy(false);}
  }

  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!client||!inspection||!canWrite)return;
    const once=password;
    setPassword('');setApproved(false);setInspection(null);setError('');setSaved(null);setBusy(true);
    try{
      const reply=await api.urbackupSaveManagement(csrf,username,once,
        client.id,client.name,platform,schedule,retention,exclusions,
        inspection.revision,confirm);
      if(reply?.api_version!=='v1'||reply.source!=='urbackup_selected_client_settings_readback'||
        reply.scope!=='one_selected_client_file_policy'||reply.data_simulated!==false||
        reply.client_id!==client.id||reply.client_name!==client.name||
        reply.client_os!==platform||reply.schedule!==schedule||
        reply.retention!==retention||reply.exclusions!==exclusions||
        reply.policy_saved!==true||reply.policy_readback_verified!==true||
        reply.effective_client_folders_verified!==false||
        reply.automatic_backups_active!==false||reply.backup_completed!==false||
        reply.restore_verified!==false||reply.credentials_stored!==false){
        throw new Error('Unverified policy response');
      }
      setSaved(reply);
    }catch(cause){
      setError(cause instanceof ApiError&&cause.status===429
        ?'Policy cooldown active. Review actual UrBackup settings before another change.'
        :'Outcome not confirmed. UrBackup may have applied changes; inspect the client before retrying.');
    }finally{setBusy(false);}
  }

  return <section aria-label="Automatic backup management" className="backup-review content-stack">
    <h3>Manage schedules, exclusions and retention</h3>
    <p className="small-muted">The UrBackup server handles recurring file backups. Changes affect only the selected client's file policy; Windows image settings are not modified.</p>
    <p>Selected computer: <strong>{client?.name||'Choose a computer above'}</strong></p>
    <form className="field-form narrow-form" aria-label="Review current file-backup policy" onSubmit={event=>void inspect(event)}>
      <label htmlFor="manage-account">Restricted UrBackup configuration account</label>
      <input id="manage-account" value={username} autoComplete="off" maxLength={64} required
        onChange={event=>setUsername(event.target.value)}/>
      <label htmlFor="manage-password">UrBackup policy password (one-time)</label>
      <input id="manage-password" type="password" value={password} autoComplete="off" required
        onChange={event=>setPassword(event.target.value)}/>
      <button type="submit" className="btn btn-secondary" disabled={!ready||!password||busy}>
        Review actual server policy
      </button>
    </form>
    {inspection&&<div role="region" aria-label="Reviewed UrBackup policy">
      <p className="small-muted">Current provider-reported values (read back for this client):</p>
      <p>Incremental interval: <strong>{inspection.schedule_seconds.incremental} seconds</strong>.
        Full interval: <strong>{inspection.schedule_seconds.full} seconds</strong>.</p>
      <p>Maximum retained file backups: incremental <strong>{inspection.retention_max_counts.incremental}</strong>,
        full <strong>{inspection.retention_max_counts.full}</strong>.</p>
      <p>Minimum retention values: incremental {inspection.retention_min_counts.incremental},
        full {inspection.retention_min_counts.full}. Maximum counts are not age-based retention guarantees.</p>
      <p>Current exclusion patterns: <code>{inspection.excluded_patterns||'(none)'}</code></p>
    </div>}
    <form className="field-form narrow-form" aria-label="Apply reviewed automatic file-backup policy" onSubmit={event=>void save(event)}>
      <label htmlFor="manage-frequency">Automatic file backup schedule</label>
      <select id="manage-frequency" value={schedule} disabled={busy}
        onChange={event=>{setSchedule(event.target.value as Schedule);setApproved(false);}}>
        <option value="standard">Standard · incremental 5 hours; full 30 days</option>
        <option value="daily">Daily · incremental 24 hours; full 14 days</option>
        <option value="frequent">Frequent · incremental hourly; full 7 days</option>
      </select>
      <label htmlFor="manage-retention">Maximum file backup counts</label>
      <select id="manage-retention" value={retention} disabled={busy}
        onChange={event=>{setRetention(event.target.value as Retention);setApproved(false);}}>
        <option value="keep">Keep current maximum counts</option>
        <option value="compact">Compact · up to 12 incremental / 3 full</option>
        <option value="balanced">Balanced · up to 30 incremental / 6 full</option>
        <option value="extended">Extended · up to 90 incremental / 18 full</option>
      </select>
      <label htmlFor="manage-exclusions">File exclusions (replaces existing rules if changed)</label>
      <select id="manage-exclusions" value={exclusions} disabled={busy}
        onChange={event=>{setExclusions(event.target.value as Exclusions);setApproved(false);}}>
        <option value="keep">Keep current patterns</option>
        <option value="none">Clear exclusions — back up all selected files</option>
        <option value="temporary">Temporary folders · */Temp/*;*/tmp/*</option>
        <option value="developer">Developer caches · */.cache/*;*/node_modules/*</option>
      </select>
      <p className="small-muted">Reducing retention limits can allow UrBackup to delete older backup versions. Changing exclusion patterns can remove files from future backups. Inspect the current values above first.</p>
      <label>
        <input type="checkbox" checked={approved} disabled={!ready||!revisionFresh||busy}
          onChange={event=>setApproved(event.target.checked)}/>
        I have reviewed these policy changes for {client?.name||'the selected computer'} and authorise the schedule, retention and exclusions.
      </label>
      <button type="submit" className="btn btn-primary" disabled={!canWrite}>
        {busy?'Checking…':'Save reviewed management policy'}
      </button>
    </form>
    {!ready&&<p className="small-muted">Select an online observed computer and read a fresh UrBackup status list before managing policy.</p>}
    {error&&<p role="alert">{error}</p>}
    {saved&&<p role="status">UrBackup saved and read back the file policy for {saved.client_name}.
      Client folder scope, automated jobs, destination and restored files are not independently verified.</p>}
    <details>
      <summary>Check effective client backup folders</summary>
      {platform==='linux'?<>
        <p className="small-muted">Open Nexus Linux Client on the selected computer. Press “Copy local folder report” and paste the resulting read-only report below. This reports the folders UrBackup lists locally — unlike server default_dirs, which may be overridden.</p>
        <label htmlFor="local-folder-report">Locally exported UrBackup folder report</label>
        <textarea id="local-folder-report" value={localReport} rows={4} spellCheck={false}
          onChange={event=>{setLocalReport(event.target.value);setLocalReviewed(false);}}
          placeholder="Paste the report copied from Nexus Linux Client"/>
        {scope?<div role="region" aria-label="Local client folder report">
          <p>Recent, operator-supplied local readback for {scope.client_name}:</p>
          <ul>{scope.folders.map(folder=><li key={folder}><code>{folder}</code></li>)}</ul>
          <label>
            <input type="checkbox" checked={localReviewed}
              onChange={event=>setLocalReviewed(event.target.checked)}/>
            I have compared these local paths with what should be backed up.
          </label>
          <p role="status">{reviewed
            ?'Local folder list reviewed by the operator. The console has not independently authenticated this report.'
            :'Review every path. The report is not cryptographically authenticated to the selected computer.'}</p>
        </div>:<p className="small-muted">No fresh, matching local folder report. No effective source scope verified.</p>}
      </>:<p className="small-muted">Use the installed UrBackup Windows client to confirm its actual backup directories. Server defaults alone do not prove the effective source list.</p>}
      <p className="small-muted">An operator-supplied report is not independent client attestation and is never recorded as a protected-machine claim. An authenticated client-to-console evidence protocol remains a future gate.</p>
    </details>
  </section>;
}
