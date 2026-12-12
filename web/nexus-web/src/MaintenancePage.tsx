import {useCallback, useEffect, useRef, useState} from 'react';
import {api, ApiError, type Me, type MaintenanceReply, type SetupAction, type SetupStatus, type SuiteUpdatePlan} from './api';
import GlassIcon from './GlassIcon';
import './maintenance.css';

type Operation = 'repair'|'upgrade'|'autoremove';
type Action = Extract<SetupAction, 'system-update-check'|'system-update-review'|'system-update-apply'|'system-update-package-apply'|'system-update-rollback-review'|'system-update-rollback-apply'|'system-reboot'|'urbackup-install'|'docker-install'|'music-install'|'vm-host-install'|'rdp-install'|'gnome-rdp-install'|'smart-install'|'mergerfs-install'>;
type Pending = {action:Action; args:Record<string,string|number>; title:string; detail:string; backup?:boolean; reauth?:boolean; typedPhrase?:string};
const labels:Record<Operation,string>={repair:'Dependency repair',upgrade:'Full upgrade',autoremove:'Autoremove'};
const phrases:Record<Action,string>={
  'system-update-check':'CHECK FOR SYSTEM UPDATES','system-update-review':'REVIEW PACKAGE TRANSACTION',
  'system-update-apply':'APPLY REVIEWED TRANSACTION','system-update-package-apply':'APPLY NEXUS SERVER UPDATE',
  'system-update-rollback-review':'REVIEW NEXUS SERVER ROLLBACK',
  'system-update-rollback-apply':'APPLY NEXUS SERVER ROLLBACK','system-reboot':'REBOOT NEXUS SERVER',
  'urbackup-install':'INSTALL URBACKUP SERVER','docker-install':'INSTALL AND ENABLE DOCKER ENGINE',
  'music-install':'INSTALL OWNTONE MUSIC SERVER','vm-host-install':'INSTALL QEMU AND LIBVIRT',
  'rdp-install':'RDP-INSTALL','gnome-rdp-install':'GNOME-RDP-INSTALL','smart-install':'SMART-INSTALL',
  'mergerfs-install':'INSTALL MERGERFS FOR OPTIONAL POOLING'
};
const installDetails:Record<string,string>={
  'urbackup-install':'Install the pinned UrBackup Server package. Choose an empty folder on an existing mounted data volume.',
  'docker-install':'Install and start Docker from the configured Debian repositories. Docker may add firewall rules.',
  'music-install':'Install OwnTone. Music folders and private network sharing are configured separately.',
  'vm-host-install':'Install the fixed QEMU/libvirt package set; the broker refuses removals or upgrades.',
  'rdp-install':'Install the optional managed RDP profile. Remote access is configured separately.',
  'gnome-rdp-install':'Install GNOME Remote Desktop with its system service masked until configured.',
  'smart-install':'Install SMART tools. Disk sampling remains opt-in.',
  'mergerfs-install':'Install mergerfs and fuse3 only. No pool creation, disk formatting or mounting.'
};
function validReport(value:MaintenanceReply):boolean {
  const m=value?.maintenance;
  return value?.ok===true && m?.version===2 &&
    ['idle','running','completed','failed','interrupted','reboot_pending'].includes(m.state) &&
    (m.workload_blockers===null || (Array.isArray(m.workload_blockers)&&m.workload_blockers.every(x=>typeof x==='string')));
}
function observed(value:string|undefined):string {
  return typeof value==='string'?value.replaceAll('_',' '):'Unknown';
}

export default function MaintenancePage({me,onApplications,onVMs,onBackups,onStorage,onSetup}:{me:Me;onApplications:()=>void;onVMs:()=>void;onBackups:()=>void;onStorage:()=>void;onSetup:()=>void}) {
  const owner=me.role==='owner';
  const [report,setReport]=useState<MaintenanceReply|null>(null);
  const [components,setComponents]=useState<SetupStatus|null>(null);
  const [pending,setPending]=useState<Pending|null>(null);
  const [backup,setBackup]=useState(false);
  const [ack,setAck]=useState(false);
  const [backupPath,setBackupPath]=useState('');
  const [updateFile,setUpdateFile]=useState<File|null>(null);
  const [reauthPassword,setReauthPassword]=useState('');
  const [typedPhrase,setTypedPhrase]=useState('');
  const [sending,setSending]=useState(false);
  const [error,setError]=useState('');
  const [componentError,setComponentError]=useState('');
  const [notice,setNotice]=useState('');
  const [refreshing,setRefreshing]=useState(false);
  const confirmationRef=useRef<HTMLElement|null>(null);
  const updateFileRef=useRef<HTMLInputElement|null>(null);
  useEffect(()=>{if(pending){confirmationRef.current?.focus();confirmationRef.current?.scrollIntoView?.({block:'nearest',behavior:'smooth'});}},[pending]);
  const active=useRef(false), fetching=useRef(false), submitting=useRef(false), revision=useRef(0), lastComponents=useRef(0);
  const refresh=useCallback(async(force=false)=>{
    if(!active.current||!owner||fetching.current||submitting.current)return;
    fetching.current=true;
    const stamp=revision.current;
    setRefreshing(true);
    try {
      const next=await api.maintenanceStatus();
      if(!validReport(next))throw new Error('invalid_maintenance_status');
      if(!active.current||revision.current!==stamp)return;
      setReport(next);
      const busy=next.job?.state==='running'||['running','reboot_pending'].includes(next.maintenance.state);
      if(!busy&&(force||Date.now()-lastComponents.current>=12000)){
        lastComponents.current=Date.now();
        try{
          const value=await api.setupStatus();
          if(value?.ok!==true)throw new Error('invalid_component_status');
          if(active.current&&revision.current===stamp){setComponents(value);setComponentError('');}
        }catch{
          if(active.current&&revision.current===stamp){setComponents(null);setComponentError('Component status unavailable. Install controls are disabled.');}
        }
      }
    }catch(e){
      if(active.current&&revision.current===stamp){
        setReport(null);setComponents(null);
        setError(e instanceof ApiError&&(e.status===401||e.status===403)?'Owner session expired or access denied. Sign in again.':'Server status unavailable. Reconnect and verify the persistent result before retrying.');
      }
    }finally{fetching.current=false;if(active.current)setRefreshing(false);}
  },[owner]);
  useEffect(()=>{
    active.current=true;void refresh(true);
    const timer=window.setInterval(()=>void refresh(),2500);
    return()=>{active.current=false;revision.current++;window.clearInterval(timer);};
  },[refresh]);
  const m=report?.maintenance;
  const busy=!report||sending||report.job?.state==='running'||m?.state==='running'||m?.state==='reboot_pending';
  const safe=!busy&&Array.isArray(m?.workload_blockers)&&m.workload_blockers.length===0;
  const p=m?.plan;
  const plan=p?.source==='nexus_apt_simulation_v2'&&p.data_simulated===false&&typeof p.plan_id==='string'&&
    ['repair','upgrade','autoremove'].includes(p.operation)&&Array.isArray(p.rows)&&Array.isArray(p.blockers)&&
    Number.isInteger(p.expires_epoch)?p:null;
  const applicable=!!plan&&plan.rows.length>0&&!plan.blockers.length&&Date.now()<plan.expires_epoch*1000&&safe;
  const suitePlan=p?.source==='nexus_local_suite_update_v1'&&p.data_simulated===false&&
    ['nexus-suite-update','nexus-suite-rollback'].includes(p.operation)&&
    ['upload','rollback'].includes(p.archive_role)&&typeof p.archive_sha256==='string'&&
    typeof p.candidate_version==='string'&&typeof p.installed_version==='string'&&
    typeof p.plan_id==='string'&&Array.isArray(p.rows)&&Array.isArray(p.blockers)&&
    Number.isInteger(p.expires_epoch)?p as SuiteUpdatePlan:null;
  const applicableSuite=!!suitePlan&&suitePlan.rows.length>0&&!suitePlan.blockers.length&&
    Date.now()<suitePlan.expires_epoch*1000&&safe;
  const open=(next:Pending)=>{if(busy||pending)return;setBackup(false);setAck(false);setReauthPassword('');setTypedPhrase('');setError('');setPending(next);};
  async function send(action:Action,args:Record<string,string|number>={},currentPassword=''){
    if(!owner||busy||submitting.current)return;
    if(action==='system-update-apply'&&(!applicable||!backup||args.plan_id!==plan?.plan_id))return;
    if((action==='system-update-package-apply'||action==='system-update-rollback-apply')&&
       (!applicableSuite||!backup||args.plan_id!==suitePlan?.plan_id||!currentPassword))return;
    if(action==='system-reboot'&&(!safe||!backup))return;
    submitting.current=true;revision.current++;setSending(true);setError('');setNotice('');
    // Drop stale observations before a mutation. The broker serializes all jobs.
    setReport(null);
    try{
      const reply=await api.setupAction(me.csrf,action,args,currentPassword,phrases[action]);
      if(reply?.ok!==true)throw new Error('action_refused');
      if(active.current){setPending(null);setReauthPassword('');setTypedPhrase('');setNotice('Request accepted. The persistent server status below will show progress and outcome.');}
    }catch(e){
      if(active.current){setPending(null);setError(e instanceof ApiError&&(e.status===401||e.status===403)?
        'Owner session or request rejected. Sign in again if the session has expired.':
        'Request refused or outcome unknown. Check the server status before retrying.');}
    }finally{
      submitting.current=false;lastComponents.current=0;
      if(active.current){setSending(false);setReauthPassword('');setTypedPhrase('');void refresh(true);}
    }
  }
  async function uploadUpdate(){
    if(!owner||busy||pending||!updateFile||!reauthPassword)return;
    if(updateFile.size>151*1024*1024){setError('The ZIP must be 151 MiB or smaller.');return;}
    submitting.current=true;revision.current++;setSending(true);setError('');setNotice('');setReport(null);
    try{
      const reply=await api.uploadServerUpdate(me.csrf,updateFile,reauthPassword);
      if(reply?.ok!==true)throw new Error('upload_refused');
      if(active.current){setNotice('ZIP accepted for validation and package review. No package changes are applied yet.');setUpdateFile(null);if(updateFileRef.current)updateFileRef.current.value='';}
    }catch(e){
      if(active.current){setError(e instanceof ApiError&&e.status===413?'The ZIP exceeds the 151 MiB upload limit.':
        e instanceof ApiError&&e.status===403?'Owner password, session, origin or request check failed.':
        'Upload failed or its outcome is unknown. Check the server status before retrying.');}
    }finally{
      submitting.current=false;
      if(active.current){setSending(false);setReauthPassword('');void refresh(true);}
    }
  }
  function confirm(){
    if(!pending||busy)return;
    if(pending.reauth&&!reauthPassword)return;
    if(pending.typedPhrase&&typedPhrase!==pending.typedPhrase)return;
    const args={...pending.args};
    if(pending.backup){if(!backup||!safe)return;args.backup_confirmed='true';}
    if(pending.typedPhrase)args.typed_confirmation=typedPhrase;
    if(pending.action==='urbackup-install'){
      if(!ack||!backupPath.trim())return;
      args.backup_path=backupPath.trim();args.secure_admin_ack='true';
    }
    void send(pending.action,args,pending.reauth?reauthPassword:'');
  }
  if(!owner)return <section className="tile"><h2>Components &amp; maintenance</h2><p>Only the Nexus owner can manage server components and maintenance.</p></section>;
  const apps=components?.applications, vm=components?.virtualisation, ub=components?.urbackup, mergerfs=components?.mergerfs;
  const cards:Array<{name:string;state:string;version?:string|null;action:Action;available:boolean;manage:()=>void}>=[
    {name:'UrBackup Server',state:ub?.package_status==='installed'?'Installed · '+observed(ub.service_status):observed(ub?.package_status),version:ub?.version,action:'urbackup-install',available:ub?.install_available===true,manage:onBackups},
    {name:'Docker Engine',state:apps?.available!==true?'Unknown':apps.engine.installed?observed(apps.engine.service.active):'Not installed',version:apps?.engine.server_version||apps?.engine.cli_version,action:'docker-install',available:apps?.install_available===true,manage:onApplications},
    {name:'OwnTone music server',state:apps?.music?.available!==true?'Unknown':observed(apps.music.state),version:apps?.music?.package_version,action:'music-install',available:apps?.music?.install_available===true,manage:onApplications},
    {name:'QEMU / libvirt',state:vm?observed(vm.qemu.status)+' · '+observed(vm.libvirt.service_state):'Unknown',version:vm?.qemu.version,action:'vm-host-install',available:vm?.install_supported===true&&vm.qemu.status==='not_installed'&&vm.libvirt.status==='not_installed',manage:onVMs},
    {name:'Remote Desktop',state:observed(components?.rdp.state),action:'rdp-install',available:components?.rdp.state==='not_installed',manage:onSetup},
    {name:'GNOME Remote Desktop',state:observed(components?.gnome_rdp?.state),action:'gnome-rdp-install',available:components?.gnome_rdp?.gnome===true&&components.gnome_rdp.state==='not_installed',manage:onSetup},
    {name:'SMART disk tools',state:components?components.smart.tools_installed?'Installed':'Not installed':'Unknown',action:'smart-install',available:components?.smart.tools_installed===false,manage:onSetup},
    {name:'mergerfs pooling',state:observed(mergerfs?.package_status),version:mergerfs?.version,action:'mergerfs-install',available:mergerfs?.install_available===true,manage:onStorage}
  ];
  return <div className="content-stack nx-maintenance">
    <section className="tile module-hero"><div className="module-hero-top"><span className="eyebrow">SERVER ADMINISTRATION</span><button className="btn btn-light btn-small" type="button" disabled={refreshing||sending} onClick={()=>{setError('');void refresh(true);}}>Refresh status</button></div>
      <h2>Components &amp; maintenance</h2><p>Install optional server components or review system updates. Routine actions use your owner session; Nexus package updates and reboot require fresh confirmation.</p>
      {error&&<div className="error-note" role="alert">{error}</div>}{notice&&<div className="notice" role="status">{notice}</div>}
    </section>
    <section className="tile"><div className="tile-title"><span>Updates and reboot</span><span className="tag">{report?.hostname||'Server status unknown'}</span></div>
      <div className="nx-maint-stats"><div><small>Package indexes</small><strong>{Number.isInteger(m?.checked_epoch)?new Date(m!.checked_epoch!*1000).toLocaleString('en-GB'):'Not checked'}</strong></div>
        <div><small>Reboot indicator</small><strong>{m?.reboot_required===true?'Requested by package':m?.reboot_required===false?'No marker detected':'Unknown'}</strong></div>
        <div><small>Workloads</small><strong>{Array.isArray(m?.workload_blockers)?m.workload_blockers.length?'Maintenance blocked':'Known workloads quiesced':'Unknown'}</strong></div></div>
      <div className="nx-suite-update">
        <div className="nx-suite-update-heading"><div><h3>Update Nexus from a ZIP</h3><p className="small-muted">Installed release: <strong>{m?.suite_update?.installed_version||'Unknown'}</strong></p></div>
          {m?.suite_update?.rollback_available&&<span className="tag">Rollback to {m.suite_update.rollback_version}</span>}</div>
        <p className="small-muted">Choose a Nexus Suite update ZIP. Nexus checks its manifest, package identity, version, architecture, checksum and APT plan. Review is separate from installation.</p>
        <div className="nx-suite-update-form">
          <label>Update ZIP<input ref={updateFileRef} type="file" accept=".zip,application/zip" disabled={busy||!!pending} onChange={e=>setUpdateFile(e.currentTarget.files?.[0]||null)}/></label>
          <label>Current owner password<input type="password" autoComplete="current-password" value={reauthPassword}
            onChange={e=>setReauthPassword(e.target.value)} disabled={busy||!!pending}/></label>
          <button className="btn btn-primary" type="button" disabled={busy||!!pending||!updateFile||!reauthPassword}
            onClick={()=>void uploadUpdate()}>{sending?'Uploading…':'Upload and review ZIP'}</button>
        </div>
        <p className="nx-suite-update-caution">Only upload a package from a source you trust. The ZIP checksum detects file changes; publisher identity is not cryptographically verified.</p>
        {m?.suite_update?.archive_state==='invalid'&&<p className="nx-suite-update-caution" role="alert">A retained update archive failed validation. Rollback is disabled; inspect server state before continuing.</p>}
        {m?.suite_update&&m.suite_update.archive_state==='none'&&!m.suite_update.rollback_available&&<p className="small-muted">A rollback package becomes available after the first update installed through this upload flow.</p>}
        {m?.suite_update&&m.suite_update.archive_state==='present'&&m.suite_update.current_archive_version!==m.suite_update.installed_version&&!m.suite_update.rollback_available&&
          <p className="small-muted">The retained release does not match the installed version, so rollback is disabled.</p>}
        {m?.suite_update?.rollback_available&&!suitePlan&&<button className="btn btn-small" type="button" disabled={busy||!!pending}
          onClick={()=>open({action:'system-update-rollback-review',args:{},title:'Review previous Nexus release',
            detail:'Simulate restoring the previously uploaded Nexus Suite package. Nothing is changed until you review and separately approve the rollback.',reauth:true})}>
          Review rollback to {m.suite_update.rollback_version}</button>}
        {suitePlan&&<div className="nx-maint-plan">
          <h4>{suitePlan.archive_role==='rollback'?'Nexus Suite rollback review':'Nexus Suite update review'}</h4>
          <div className="nx-suite-update-meta"><span>Current: <strong>{suitePlan.installed_version}</strong></span><span>Target: <strong>{suitePlan.candidate_version}</strong></span>
            <span>Archive SHA-256: <code>{suitePlan.archive_sha256}</code></span></div>
          <p className="small-muted">{suitePlan.rows.filter(x=>x.action==='install').length} package upgrade/downgrade · {suitePlan.rows.filter(x=>x.action==='configure').length} configure · {suitePlan.rows.filter(x=>x.action==='remove').length} removals</p>
          {suitePlan.rows.length?<div className="nx-maint-table"><table aria-label="Reviewed Nexus Suite update"><thead><tr><th>Package</th><th>Action</th><th>Installed</th><th>Target</th><th>Architecture</th></tr></thead>
            <tbody>{suitePlan.rows.map((row,i)=><tr key={i}><td>{row.package}</td><td>{row.action}</td><td>{row.old||'—'}</td><td>{row.new||'—'}</td><td>{row.arch||'—'}</td></tr>)}</tbody></table></div>:<p>No package changes proposed.</p>}
          {suitePlan.blockers.length>0&&<div className="nx-maint-warning"><strong>Blocked transaction</strong><ul>{suitePlan.blockers.map((x,i)=><li key={i}>{x}</li>)}</ul></div>}
          <p className="small-muted">Review expires at {new Date(suitePlan.expires_epoch*1000).toLocaleTimeString('en-GB')}. APT rechecks this exact transaction before applying. No automatic reboot.</p>
          {suitePlan.rows.length>0&&<button className="btn btn-primary" type="button" disabled={!applicableSuite||!!pending}
            onClick={()=>open({action:suitePlan.archive_role==='rollback'?'system-update-rollback-apply':'system-update-package-apply',
              args:{plan_id:suitePlan.plan_id},title:suitePlan.archive_role==='rollback'?'Apply Nexus Suite rollback':'Apply Nexus Suite update',
              detail:'Install Nexus Suite version '+suitePlan.candidate_version+'. Services may restart; Nexus will not reboot automatically.',
              backup:true,reauth:true,typedPhrase:(suitePlan.archive_role==='rollback'?'ROLL BACK':'UPDATE')+' NEXUS-SUITE '+suitePlan.candidate_version})}>
            {suitePlan.archive_role==='rollback'?'Apply reviewed rollback':'Apply reviewed update'}</button>}
        </div>}
      </div>
      <div className="nx-maint-actions">
        <button className="btn btn-primary" disabled={busy||!!pending} onClick={()=>void send('system-update-check')}>Check for updates</button>
        {(['repair','upgrade','autoremove'] as Operation[]).map(operation=><button key={operation} className="btn" disabled={busy||!!pending} onClick={()=>void send('system-update-review',{operation})}>Review {labels[operation].toLowerCase()}</button>)}
        <button className="btn btn-danger" disabled={!safe||!!pending} onClick={()=>open({action:'system-reboot',args:{},title:'Reboot server',detail:'Request a normal reboot. The server will disconnect; Nexus will verify a new boot identity and service recovery.',backup:true})}>Reboot server</button>
      </div>
      {Array.isArray(m?.workload_blockers)&&m.workload_blockers.length>0&&<div className="nx-maint-warning"><strong>Prepare a maintenance window</strong><ul>{m.workload_blockers.map((x,i)=><li key={i}>{x}</li>)}</ul><small>Checking and previewing updates is still available. Package changes and reboot require known workloads to be quiesced.</small></div>}
      {m&&<div className={'nx-maint-job '+(['failed','interrupted'].includes(m.state)?'nx-maint-warning':'')} role="status"><strong>{observed(m.state)} · {observed(m.stage)}</strong><div>{m.message}</div>{report?.job?.state==='running'&&<small>Current operation: {observed(report.job.action)}</small>}</div>}
      {!m&&<p className="small-muted">{sending?'Submitting request…':'Waiting for verified server status.'}</p>}
      {plan&&<div className="nx-maint-plan"><h3>{labels[plan.operation]} · review</h3>
        <p className="small-muted">{plan.rows.filter(x=>x.action==='install').length} install/upgrade · {plan.rows.filter(x=>x.action==='remove').length} remove · {plan.rows.filter(x=>x.action==='configure').length} configure</p>
        {plan.rows.length?<div className="nx-maint-table"><table aria-label="Reviewed package transaction"><thead><tr><th>Package</th><th>Action</th><th>Installed</th><th>Candidate</th><th>Arch</th></tr></thead>
          <tbody>{plan.rows.map((row,i)=><tr key={i} className={row.action==='remove'?'nx-maint-remove':undefined}><td>{row.package}</td><td>{row.action}</td><td>{row.old||'—'}</td><td>{row.new||'—'}</td><td>{row.arch||'—'}</td></tr>)}</tbody></table></div>:<p>No package changes proposed.</p>}
        {plan.blockers.length>0&&<div className="nx-maint-warning"><strong>Blocked transaction</strong><ul>{plan.blockers.map((x,i)=><li key={i}>{x}</li>)}</ul></div>}
        <p className="small-muted">Review expires at {new Date(plan.expires_epoch*1000).toLocaleTimeString('en-GB')}. APT rechecks the plan before applying it. No automatic reboot.</p>
        {plan.rows.length>0&&<button className="btn btn-primary" disabled={!applicable||!!pending} onClick={()=>open({action:'system-update-apply',args:{plan_id:plan.plan_id},title:'Apply reviewed '+labels[plan.operation].toLowerCase(),detail:'Apply only the reviewed package changes. Services may restart; Nexus will not automatically reboot.',backup:true})}>Apply reviewed {labels[plan.operation].toLowerCase()}</button>}
      </div>}
    </section>
    {pending&&<section className="tile nx-maint-confirm" aria-label="Confirm server action" ref={confirmationRef} tabIndex={-1}><div className="tile-title"><span>{pending.title}</span><button type="button" className="btn btn-small" disabled={sending} onClick={()=>{setPending(null);setReauthPassword('');setTypedPhrase('');}}>Cancel</button></div>
      <p>{pending.detail}</p>
      {pending.backup&&<label className="nx-maint-check"><input type="checkbox" checked={backup} onChange={e=>setBackup(e.target.checked)}/>I have independently verified backup and recovery access, drained workloads and accepted downtime.</label>}
      {pending.reauth&&<div className="field-form narrow-form"><label htmlFor="nx-maint-reauth">Re-enter current owner password</label><input id="nx-maint-reauth" type="password" autoComplete="current-password" value={reauthPassword} onChange={e=>setReauthPassword(e.target.value)}/></div>}
      {pending.typedPhrase&&<div className="field-form narrow-form"><label htmlFor="nx-maint-typed-confirm">Type this release confirmation exactly: <code>{pending.typedPhrase}</code></label><input id="nx-maint-typed-confirm" value={typedPhrase} autoComplete="off" onChange={e=>setTypedPhrase(e.target.value)}/></div>}
      {pending.action==='urbackup-install'&&<div className="field-form narrow-form"><label htmlFor="nx-urbackup-folder">Empty backup folder on mounted data volume</label><input id="nx-urbackup-folder" value={backupPath} placeholder="/mnt/backups/urbackup" onChange={e=>setBackupPath(e.target.value)}/><label className="nx-maint-check"><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I will configure a separate UrBackup administrator account before allowing access to backups.</label></div>}
      <button className={'btn '+(pending.action==='system-reboot'?'btn-danger':'btn-primary')} disabled={busy||(pending.backup&&(!backup||!safe))||(pending.reauth&&!reauthPassword)||(pending.typedPhrase&&typedPhrase!==pending.typedPhrase)||(pending.action==='system-update-apply'&&(!applicable||pending.args.plan_id!==plan?.plan_id))||((pending.action==='system-update-package-apply'||pending.action==='system-update-rollback-apply')&&(!applicableSuite||pending.args.plan_id!==suitePlan?.plan_id))||(pending.action==='urbackup-install'&&(!ack||!backupPath.trim()))} onClick={confirm}>{pending.title}</button>
      <p className="small-muted">{pending.reauth?'Sensitive update actions require the current owner password.':'Authorised by your current owner session.'}</p>
    </section>}
    <section className="tile"><div className="tile-title"><span>Install optional components</span><button className="btn btn-small" onClick={onApplications}>Applications</button></div>
      {componentError&&<div className="error-note">{componentError}</div>}
      <div className="nx-maint-components">{cards.map(card=><article className="nx-maint-component" key={card.action}><div className="nx-maint-component-title"><GlassIcon name={card.action==='vm-host-install'?'vms':card.action==='mergerfs-install'||card.action==='smart-install'?'storage':card.action==='urbackup-install'?'backups':'docker'}/><div><strong>{card.name}</strong><small>{card.state}{card.version?' · '+card.version:''}</small></div></div><p className="small-muted">{installDetails[card.action]}</p><div className="nx-maint-actions">
        {card.available&&<button className="btn btn-primary btn-small" disabled={busy||!!pending||!components} onClick={()=>open({action:card.action,args:{},title:'Install '+card.name,detail:installDetails[card.action]})}>Install</button>}
        <button className="btn btn-small" onClick={card.manage}>Manage</button>
      </div></article>)}</div>
      <p className="small-muted">Optional installation is separate from host package maintenance. No application, VM or storage operation runs automatically.</p>
    </section>
  </div>;
}

