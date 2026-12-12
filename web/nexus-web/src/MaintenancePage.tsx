import {useCallback, useEffect, useRef, useState} from 'react';
import {api, ApiError, type Me, type MaintenanceReply, type SetupAction, type SetupStatus} from './api';
import GlassIcon from './GlassIcon';
import './maintenance.css';

type Operation = 'repair'|'upgrade'|'autoremove';
type Action = Extract<SetupAction, 'system-update-check'|'system-update-review'|'system-update-apply'|'system-reboot'|'urbackup-install'|'docker-install'|'music-install'|'vm-host-install'|'rdp-install'|'gnome-rdp-install'|'smart-install'|'mergerfs-install'>;
type Pending = {action:Action; args:Record<string,string|number>; title:string; detail:string; backup?:boolean};
const labels:Record<Operation,string>={repair:'Dependency repair',upgrade:'Full upgrade',autoremove:'Autoremove'};
const phrases:Record<Action,string>={
  'system-update-check':'CHECK FOR SYSTEM UPDATES','system-update-review':'REVIEW PACKAGE TRANSACTION',
  'system-update-apply':'APPLY REVIEWED TRANSACTION','system-reboot':'REBOOT NEXUS SERVER',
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
  const [sending,setSending]=useState(false);
  const [error,setError]=useState('');
  const [componentError,setComponentError]=useState('');
  const [notice,setNotice]=useState('');
  const [refreshing,setRefreshing]=useState(false);
  const confirmationRef=useRef<HTMLElement|null>(null);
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
  const open=(next:Pending)=>{if(busy||pending)return;setBackup(false);setAck(false);setError('');setPending(next);};
  async function send(action:Action,args:Record<string,string|number>={}){
    if(!owner||busy||submitting.current)return;
    if(action==='system-update-apply'&&(!applicable||!backup||args.plan_id!==plan?.plan_id))return;
    if(action==='system-reboot'&&(!safe||!backup))return;
    submitting.current=true;revision.current++;setSending(true);setError('');setNotice('');
    // Drop stale observations before a mutation. The broker serializes all jobs.
    setReport(null);
    try{
      const reply=await api.setupAction(me.csrf,action,args,'',phrases[action]);
      if(reply?.ok!==true)throw new Error('action_refused');
      if(active.current){setPending(null);setNotice('Request accepted. The persistent server status below will show progress and outcome.');}
    }catch(e){
      if(active.current){setPending(null);setError(e instanceof ApiError&&(e.status===401||e.status===403)?
        'Owner session or request rejected. Sign in again if the session has expired.':
        'Request refused or outcome unknown. Check the server status before retrying.');}
    }finally{
      submitting.current=false;lastComponents.current=0;
      if(active.current){setSending(false);void refresh(true);}
    }
  }
  function confirm(){
    if(!pending||busy)return;
    const args={...pending.args};
    if(pending.backup){if(!backup||!safe)return;args.backup_confirmed='true';}
    if(pending.action==='urbackup-install'){
      if(!ack||!backupPath.trim())return;
      args.backup_path=backupPath.trim();args.secure_admin_ack='true';
    }
    void send(pending.action,args);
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
      <h2>Components &amp; maintenance</h2><p>Install optional server components or review operating-system updates. Your signed-in owner session authorises routine actions; package changes and reboot still require a review.</p>
      {error&&<div className="error-note" role="alert">{error}</div>}{notice&&<div className="notice" role="status">{notice}</div>}
    </section>
    <section className="tile"><div className="tile-title"><span>Updates and reboot</span><span className="tag">{report?.hostname||'Server status unknown'}</span></div>
      <div className="nx-maint-stats"><div><small>Package indexes</small><strong>{Number.isInteger(m?.checked_epoch)?new Date(m!.checked_epoch!*1000).toLocaleString('en-GB'):'Not checked'}</strong></div>
        <div><small>Reboot indicator</small><strong>{m?.reboot_required===true?'Requested by package':m?.reboot_required===false?'No marker detected':'Unknown'}</strong></div>
        <div><small>Workloads</small><strong>{Array.isArray(m?.workload_blockers)?m.workload_blockers.length?'Maintenance blocked':'Known workloads quiesced':'Unknown'}</strong></div></div>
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
    {pending&&<section className="tile nx-maint-confirm" aria-label="Confirm server action" ref={confirmationRef} tabIndex={-1}><div className="tile-title"><span>{pending.title}</span><button type="button" className="btn btn-small" disabled={sending} onClick={()=>setPending(null)}>Cancel</button></div>
      <p>{pending.detail}</p>
      {pending.backup&&<label className="nx-maint-check"><input type="checkbox" checked={backup} onChange={e=>setBackup(e.target.checked)}/>I have independently verified backup and recovery access, drained workloads and accepted downtime.</label>}
      {pending.action==='urbackup-install'&&<div className="field-form narrow-form"><label htmlFor="nx-urbackup-folder">Empty backup folder on mounted data volume</label><input id="nx-urbackup-folder" value={backupPath} placeholder="/mnt/backups/urbackup" onChange={e=>setBackupPath(e.target.value)}/><label className="nx-maint-check"><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I will configure a separate UrBackup administrator account before allowing access to backups.</label></div>}
      <button className={'btn '+(pending.action==='system-reboot'?'btn-danger':'btn-primary')} disabled={busy||(pending.backup&&(!backup||!safe))||(pending.action==='system-update-apply'&&(!applicable||pending.args.plan_id!==plan?.plan_id))||(pending.action==='urbackup-install'&&(!ack||!backupPath.trim()))} onClick={confirm}>{pending.title}</button>
      <p className="small-muted">Authorised by your current owner session. No password re-entry.</p>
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
