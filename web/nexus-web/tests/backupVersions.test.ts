import {describe,expect,it} from 'vitest';
import {parseSelectedFileVersions,readableVersionLabel} from '../src/backupVersions';
import type {UrBackupFileVersionsReply} from '../src/api';

const epoch=1796560800;
const listed=():UrBackupFileVersionsReply=>({
  api_version:'v1',source:'urbackup_authenticated_backups_api',
  scope:'one_selected_client_file_version_metadata',
  data_simulated:false,authenticated:true,
  client_id:31,client_name:'DebianLab',observed_epoch:epoch,
  file_versions:[{
    backup_id:101,backuptime_epoch:epoch-500,
    kind:'full_file',size_bytes:1073741824,
    archived:false,delete_pending:false,
  }],
  returned_count:1,provider_record_count:1,limited_to_recent_50:false,
  file_contents_included:false,credentials_stored:false,
  backup_integrity_verified:false,download_available_verified:false,
  restore_verified:false,privileged_actions:false,
  note:'Provider metadata only',
});

describe('Alpha3-57 client-specific version metadata validation',()=>{
  it('accepts only a current, matching, unverified provider snapshot',()=>{
    const parsed=parseSelectedFileVersions(listed(),31,'DebianLab',epoch);
    expect(parsed?.file_versions[0].backup_id).toBe(101);
    expect(readableVersionLabel(parsed!.file_versions[0])).toBe('Backup 101');
    expect(parsed?.restore_verified).toBe(false);
    expect(parsed?.file_contents_included).toBe(false);
  });

  it('rejects wrong client and all simulated/privileged/integrity claims',()=>{
    for(const input of [
      {...listed(),client_id:32},
      {...listed(),client_name:'Other'},
      {...listed(),data_simulated:true},
      {...listed(),credentials_stored:true},
      {...listed(),file_contents_included:true},
      {...listed(),restore_verified:true},
      {...listed(),backup_integrity_verified:true},
      {...listed(),download_available_verified:true},
      {...listed(),privileged_actions:true},
      {...listed(),observed_epoch:epoch-1000},
    ])expect(parseSelectedFileVersions(input,31,'DebianLab',epoch)).toBeNull();
  });

  it('rejects duplicate IDs, future timestamps, malformed sizes and counts',()=>{
    const first=listed().file_versions[0];
    for(const input of [
      {...listed(),file_versions:[first,first],returned_count:2,provider_record_count:2},
      {...listed(),file_versions:[{...first,backuptime_epoch:epoch+90000}]},
      {...listed(),file_versions:[{...first,size_bytes:-1}]},
      {...listed(),file_versions:[{...first,kind:'image'}]},
      {...listed(),file_versions:[{...first,delete_pending:'false'}]},
      {...listed(),provider_record_count:2},
      {...listed(),limited_to_recent_50:true},
      {...listed(),returned_count:2},
    ])expect(parseSelectedFileVersions(input,31,'DebianLab',epoch)).toBeNull();
  });

  it('preserves honest empty and limited views',()=>{
    expect(parseSelectedFileVersions(
      {...listed(),file_versions:[],returned_count:0,provider_record_count:0},
      31,'DebianLab',epoch)?.file_versions).toEqual([]);
    const fifty=Array.from({length:50},(_,index)=>({
      ...listed().file_versions[0],backup_id:index+1,
      backuptime_epoch:epoch-index*10,
    }));
    const response={...listed(),file_versions:fifty,returned_count:50,
      provider_record_count:120,limited_to_recent_50:true};
    expect(parseSelectedFileVersions(response,31,'DebianLab',epoch)?.limited_to_recent_50)
      .toBe(true);
    expect(parseSelectedFileVersions({...response,returned_count:49},31,'DebianLab',epoch))
      .toBeNull();
  });
});
