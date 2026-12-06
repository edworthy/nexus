import type {UrBackupFileVersionsReply} from './api';

/** Validate every provider-supplied field before enabling a version selection. */
export function parseSelectedFileVersions(
    value: unknown, expectedId:number, expectedName:string,
    nowEpoch=Math.floor(Date.now()/1000)):UrBackupFileVersionsReply|null {
  if(value===null||typeof value!=='object'||Array.isArray(value))return null;
  const response=value as Partial<UrBackupFileVersionsReply>;
  if(response.api_version!=='v1'||
      response.source!=='urbackup_authenticated_backups_api'||
      response.scope!=='one_selected_client_file_version_metadata'||
      response.data_simulated!==false||response.authenticated!==true||
      response.client_id!==expectedId||response.client_name!==expectedName||
      !Number.isSafeInteger(response.observed_epoch)||
      Math.abs(nowEpoch-(response.observed_epoch??0))>120||
      response.file_contents_included!==false||
      response.credentials_stored!==false||
      response.backup_integrity_verified!==false||
      response.download_available_verified!==false||
      response.restore_verified!==false||response.privileged_actions!==false||
      !Number.isSafeInteger(response.returned_count)||
      !Number.isSafeInteger(response.provider_record_count)||
      (response.provider_record_count??-1)<0||
      !Array.isArray(response.file_versions)||
      response.file_versions.length>50||
      response.returned_count!==response.file_versions.length||
      (response.provider_record_count??0)<response.file_versions.length||
      response.limited_to_recent_50!==((response.provider_record_count??0)>50)||
      ((response.provider_record_count??0)>50 && response.file_versions.length!==50)||
      ((response.provider_record_count??0)<=50 &&
       response.provider_record_count!==response.file_versions.length))
    return null;
  const seen=new Set<number>();
  let lastTime=Number.POSITIVE_INFINITY;
  for(const entry of response.file_versions){
    if(entry===null||typeof entry!=='object'||
        !Number.isSafeInteger(entry.backup_id)||entry.backup_id<=0||
        seen.has(entry.backup_id)||
        !Number.isSafeInteger(entry.backuptime_epoch)||
        entry.backuptime_epoch<946684800||
        entry.backuptime_epoch>nowEpoch+86400||
        entry.backuptime_epoch>lastTime||
        !['full_file','incremental_file'].includes(entry.kind)||
        (entry.size_bytes!==null &&
          (!Number.isSafeInteger(entry.size_bytes)||entry.size_bytes<0))||
        typeof entry.archived!=='boolean'||
        typeof entry.delete_pending!=='boolean')return null;
    seen.add(entry.backup_id);
    lastTime=entry.backuptime_epoch;
  }
  return response as UrBackupFileVersionsReply;
}

export function readableVersionLabel(
    version:UrBackupFileVersionsReply['file_versions'][number]):string {
  return 'Backup ' + version.backup_id;
}
