import {describe,it,expect} from 'vitest';
import {buildBackupFleetOverview} from '../src/backupFleetOverview';
import type {UrBackupClientsReply} from '../src/api';

const now=1796500000;
const client=(id:number,name:string,online:boolean|null,
  lastFile:number|null,fileStatus:'reported_ok'|'reported_not_ok'|'unknown'):
  UrBackupClientsReply['clients'][number]=>({
    id,name,online,file_status:fileStatus,image_status:'unknown',
    last_file_backup_epoch:lastFile,last_image_backup_epoch:null
  });
const base:UrBackupClientsReply={
  api_version:'v1',source:'urbackup_authenticated_status_api',
  scope:'local_urbackup_status_only',data_simulated:false,
  observed_epoch:now,authenticated:true,client_count:4,
  credentials_stored:false,client_ips_included:false,
  restore_verified:false,privileged_actions:false,note:'Real provider data only',
  clients:[
    client(1,'Recent PC',true,now-120,'reported_ok'),
    client(2,'Offline PC',false,now-200,'reported_ok'),
    client(3,'Unknown PC',null,now-100,'reported_ok'),
    client(4,'No Backup PC',true,null,'unknown')
  ]
};

describe('Alpha3-45 one-time UrBackup fleet overview',()=>{
  it('shows no guessed counters or clients before a real status lookup',()=>{
    const report=buildBackupFleetOverview(null,now);
    expect(report.state).toBe('not_loaded');
    expect(report.clientCount).toBeNull();
    expect(report.providerRecentCount).toBeNull();
    expect(report.rows).toEqual([]);
    expect(report.backupIntegrityVerified).toBe(false);
    expect(report.restoreVerified).toBe(false);
  });

  it('classifies only genuinely provider-reported recent backups as recent',()=>{
    const report=buildBackupFleetOverview(base,now);
    expect(report.state).toBe('observed');
    expect(report.clientCount).toBe(4);
    expect(report.providerRecentCount).toBe(1);
    expect(report.attentionCount).toBe(2);
    expect(report.unverifiedCount).toBe(1);
    expect(report.rows.map(row=>row.category)).toEqual([
      'reported_recent','attention_needed','unverified','attention_needed']);
    expect(report.rows[0].reason).toMatch(/restore not verified/);
    expect(report.providerReportedOnly).toBe(true);
    expect(report.historyAndLogsIncluded).toBe(false);
    expect(report.backupIntegrityVerified).toBe(false);
    expect(report.restoreVerified).toBe(false);
  });

  it('invalidates all current classifications when the one-time snapshot expires',()=>{
    const report=buildBackupFleetOverview({...base,observed_epoch:now-1900,
      clients:base.clients.map(c=>({...c,
        last_file_backup_epoch:c.last_file_backup_epoch===null?null:c.last_file_backup_epoch-1900}))},now);
    expect(report.state).toBe('stale');
    expect(report.providerRecentCount).toBe(0);
    expect(report.attentionCount).toBe(0);
    expect(report.unverifiedCount).toBe(4);
    expect(report.rows.every(row=>row.category==='unverified')).toBe(true);
    expect(report.rows.every(row=>row.reason.includes('Snapshot outdated'))).toBe(true);
  });

  it('treats provider errors, old backup, unknown status and future timestamps conservatively',()=>{
    const source={...base,client_count:4,clients:[
      client(5,'Reported failure',true,now-30,'reported_not_ok'),
      client(6,'Old backup',true,now-8*86400,'reported_ok'),
      client(7,'Unknown file result',true,now-30,'unknown'),
      client(8,'Timestamp ahead',true,now+60,'reported_ok')
    ]};
    const report=buildBackupFleetOverview(source,now);
    expect(report.rows.map(row=>row.category)).toEqual([
      'attention_needed','attention_needed','unverified','unverified']);
    expect(report.providerRecentCount).toBe(0);
    expect(report.restoreVerified).toBe(false);
  });

  it('does not infer file backup success from image status',()=>{
    const source={...base,client_count:1,clients:[{
      ...client(9,'Image only',true,null,'unknown'),
      image_status:'reported_ok' as const,
      last_image_backup_epoch:now-100
    }]};
    const report=buildBackupFleetOverview(source,now);
    expect(report.attentionCount).toBe(1);
    expect(report.providerRecentCount).toBe(0);
  });

  it('returns zero observations only when the provider actually returns an empty list',()=>{
    const report=buildBackupFleetOverview({...base,client_count:0,clients:[]},now);
    expect(report.state).toBe('observed');
    expect(report.clientCount).toBe(0);
    expect(report.rows).toEqual([]);
  });

  it('rejects inconsistent count, duplicate IDs and unsafe client fields',()=>{
    const invalid=[
      {...base,client_count:3},
      {...base,clients:[base.clients[0],base.clients[0],...base.clients.slice(2)]},
      {...base,clients:[{...base.clients[0],name:'Bad\nClient'},...base.clients.slice(1)]},
      {...base,clients:[{...base.clients[0],online:'yes' as unknown as boolean},...base.clients.slice(1)]},
      {...base,clients:[{...base.clients[0],last_file_backup_epoch:now+900},...base.clients.slice(1)]},
      {...base,clients:[{...base.clients[0],last_image_backup_epoch:-1},...base.clients.slice(1)]},
      {...base,restore_verified:true as false},
      {...base,data_simulated:true as false}
    ];
    for(const source of invalid){
      const report=buildBackupFleetOverview(source,now);
      expect(report.state).toBe('unavailable');
      expect(report.clientCount).toBeNull();
      expect(report.rows).toEqual([]);
    }
  });

  it('does not display an impossible future snapshot as valid or fresh',()=>{
    expect(buildBackupFleetOverview({...base,observed_epoch:now+600},now).state)
      .toBe('unavailable');
    expect(buildBackupFleetOverview(base,Number.NaN).state)
      .toBe('unavailable');
  });
});
