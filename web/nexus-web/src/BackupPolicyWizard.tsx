import {useEffect,useState,type FormEvent} from 'react';
import {api,ApiError,type UrBackupClientsReply,type UrBackupStatus,type UrBackupScheduleReply} from './api';

type Client=UrBackupClientsReply['clients'][number];
type Os='windows'|'linux';
type Mode='files'|'windows_image'|'both';
type Schedule='standard'|'daily'|'frequent';
type Props={client:Client|null;platform:Os;server:UrBackupStatus|null;csrf:string;observedEpoch:number|null};

export default function BackupPolicyWizard({client,platform,server,csrf,observedEpoch}:Props) {
  const [mode,setMode]=useState<Mode>('files');
  const [schedule,setSchedule]=useState<Schedule>('standard');
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [agreed,setAgreed]=useState(false);
  const [saving,setSaving]=useState(false);
  const [result,setResult]=useState<UrBackupScheduleReply|null>(null);
  const [error,setError]=useState<string|null>(null);

  useEffect(()=>{
    setMode('files');setPassword('');setAgreed(false);
    setResult(null);setError(null);
  },[platform,client?.id,client?.name,observedEpoch]);

  const reachable=server?.package_status==='installed'&&
    server.service_status==='active'&&
    server.local_web_port.status==='reachable_unverified';
  const age=observedEpoch===null?Infinity:Date.now()/1000-observedEpoch;
  const ready=Boolean(reachable&&client?.online===true&&age>=-300&&age<=300);
  const canSave=Boolean(ready&&!saving&&username.trim()&&password&&agreed);
  const confirmation=platform==='linux'
    ?'CONFIGURE LINUX FILE BACKUPS':'CONFIGURE WINDOWS BACKUPS';

  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!client||!canSave||(platform==='linux'&&mode!=='files'))return;
    const once=password;
    setPassword('');setAgreed(false);setSaving(true);setResult(null);setError(null);
    try{
      const response=await api.urbackupConfigureSchedule(csrf,username,once,
        client.id,client.name,platform,mode,schedule,confirmation);
      const valid=response?.api_version==='v1'&&
        response.source==='urbackup_client_settings_readback'&&
        response.scope==='one_selected_client_schedule'&&
        response.data_simulated===false&&
        response.client_id===client.id&&response.client_name===client.name&&
        response.client_os===platform&&response.backup_mode===mode&&
        response.schedule===schedule&&
        response.policy_saved===true&&response.policy_readback_verified===true&&
        response.client_os_verified===false&&
        response.client_backup_folders_verified===false&&
        response.global_image_enabled_verified===false&&
        response.automatic_backups_active===false&&
        response.backup_repository_verified===false&&
        response.backup_completed===false&&response.restore_verified===false&&
        response.credentials_stored===false;
      if(!valid)throw new Error('Unexpected UrBackup policy response');
      setResult(response);
    }catch(cause){
      setError(cause instanceof ApiError&&cause.status===403
        ? 'UrBackup denied the selected-client configuration account. Verify status, settings and client_settings permissions.'
        :cause instanceof ApiError&&cause.status===429
          ? 'Configuration cooldown active. Verify settings in UrBackup before attempting another change.'
          :'Configuration outcome unverified. UrBackup may have applied a change; inspect this client in UrBackup before retrying.');
    }finally{setSaving(false);}
  }

  return <section aria-label="Console backup policy setup" className="backup-review content-stack">
    <h3>Set up automatic backups</h3>
    <p className="small-muted">Choose a computer, backup type and schedule. Nexus saves the selected client's UrBackup schedule through a one-time, restricted account. Backup folders, repository availability and successful recovery are separate checks.</p>
    <p role="status">{client
      ?client.online===true?'Selected computer: '+client.name+' (online, provider-reported)'
        :'Selected computer: '+client.name+' (not reported online)'
      :'Select a computer from the observed list above to configure it.'}</p>
    <form onSubmit={event=>void submit(event)} aria-label="Save one computer backup schedule" className="field-form narrow-form">
      <label htmlFor="backup-policy-mode">What should be backed up?</label>
      <select id="backup-policy-mode" value={mode} disabled={saving}
        onChange={e=>{const next=e.target.value;if(next==='files'||next==='windows_image'||next==='both'){setMode(platform==='linux'?'files':next);setResult(null);}}}>
        <option value="files">Files and folders</option>
        {platform==='windows'&&<option value="windows_image">Windows C: volume image</option>}
        {platform==='windows'&&<option value="both">Files + Windows C: image</option>}
      </select>
      {platform==='linux'&&<p className="small-muted">Linux UrBackup supports file backups only. A Linux system image/bootable recovery flow needs a separately tested backup and rescue tool.</p>}
      {mode!=='windows_image'&&<p className="small-muted">Select folders on the installed client or its approved local helper. Nexus cannot yet prove that UrBackup has accepted the source folder list.</p>}
      {mode!=='files'&&<p className="small-muted">Windows image settings target the C: volume only, not an independently verified entire-disk or bare-metal restore. Global image policy and eligibility still need checking.</p>}
      <label htmlFor="backup-policy-schedule">Automatic backup frequency</label>
      <select id="backup-policy-schedule" value={schedule} disabled={saving}
        onChange={e=>{const next=e.target.value;if(next==='standard'||next==='daily'||next==='frequent'){setSchedule(next);setResult(null);}}}>
        <option value="standard">Standard · file changes 5h / full files 30 days</option>
        <option value="daily">Daily · file changes 24h / full files 14 days</option>
        <option value="frequent">Frequent · file changes hourly / full files weekly</option>
      </select>
      <p className="small-muted">For image backups, the equivalent image intervals are also saved. UrBackup handles the recurring schedule once the server and client are configured and able to communicate.</p>
      <p className="small-muted">Use a dedicated UrBackup user with <code>status</code>, <code>settings</code> and per-client <code>client_settings</code> permissions. Do not grant <code>general_settings</code> or global administrator access for this task.</p>
      <label htmlFor="policy-username">UrBackup configuration account</label>
      <input id="policy-username" required maxLength={64} autoComplete="off"
        value={username} onChange={e=>setUsername(e.target.value)}/>
      <label htmlFor="policy-password">Configuration password (one-time)</label>
      <input id="policy-password" type="password" required autoComplete="off"
        value={password} onChange={e=>setPassword(e.target.value)}/>
      <label>
        <input type="checkbox" disabled={!ready||saving} checked={agreed}
          onChange={e=>setAgreed(e.target.checked)}/>
        I authorise changing the backup schedule for the selected {platform==='linux'?'Linux':'Windows'} computer.
      </label>
      <button type="submit" className="btn btn-primary" disabled={!canSave}>
        {saving?'Saving client policy…':'Save automatic backup policy'}
      </button>
    </form>
    {!ready&&<p className="small-muted">Before saving: verify the Nexus UrBackup service, read a fresh status list and select an online computer. The client OS is chosen by you, not detected or verified by this API.</p>}
    {error&&<p role="alert">{error}</p>}
    {result&&<p role="status">
      UrBackup returned and read back the selected client schedule. This does <strong>not</strong> confirm your folders, backup repository, actual automatic jobs, image availability or a successful restore.
    </p>}
    <details><summary>Why isn't Linux system imaging enabled?</summary>
      <p className="small-muted">The official UrBackup Linux client does not perform image backups. Linux full-system protection will need an audited local helper and a tested rescue and restore workflow before the console can offer it as an active option.</p>
    </details>
  </section>;
}
