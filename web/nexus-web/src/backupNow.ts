import type {UrBackupFileProgressReply,UrBackupFileHistoryReply} from './api';

export type BackupNowObservation={
  state:'awaiting_observation'|'active_reported'|'no_action_reported'|
        'provider_recent_record'|'provider_problem'|'unavailable';
  text:string;
  percent:number|null;
  independentlyVerified:false;
  restoreVerified:false;
};

/** Pure interpretation. Never infers completed/verified backup from 100% progress. */
export function assessBackupNowObservation(
  clientId:number,clientName:string,startedAt:number,now:number,
  progress:UrBackupFileProgressReply|null,
  history:UrBackupFileHistoryReply|null=null,
):BackupNowObservation {
  const base=(state:BackupNowObservation['state'],text:string,percent:number|null=null):
    BackupNowObservation=>({state,text,percent,independentlyVerified:false,restoreVerified:false});
  if (!Number.isSafeInteger(clientId)||clientId<=0||!clientName||
      !Number.isSafeInteger(startedAt)||!Number.isSafeInteger(now)||
      startedAt>now+60||now-startedAt>86400)
    return base('unavailable','Client identity or observation window is unavailable.');
  if(progress){
    if(progress.api_version!=='v1'||progress.source!=='urbackup_authenticated_progress_api'||
       progress.scope!=='selected_client_file_actions_only'||progress.data_simulated!==false||
       progress.client_id!==clientId||progress.client_name!==clientName||
       progress.backup_completed!==false||progress.restore_verified!==false||
       progress.credentials_stored!==false||!Number.isSafeInteger(progress.observed_epoch)||
       Math.abs(now-progress.observed_epoch)>120||
       !Array.isArray(progress.actions)||progress.actions.length>128||
       !['active_file_actions','none_reported'].includes(progress.progress_state))
       return base('unavailable','UrBackup progress response was not verifiable.');
    if(progress.actions.length>0){
      if(progress.progress_state!=='active_file_actions'||
         progress.actions.some(a=>!Number.isSafeInteger(a.action_id)||a.action_id<0||
           !['full_file','incremental_file'].includes(a.kind)||
           !(a.percent===null||(Number.isFinite(a.percent)&&a.percent>=0&&a.percent<=100))))
        return base('unavailable','Unexpected UrBackup backup action data.');
      const max=Math.max(...progress.actions.map(a=>a.percent??0));
      const pct=progress.actions.some(a=>a.percent!==null)?max:null;
      return base('active_reported','UrBackup reports an active file-backup action. Even 100% progress is not completion proof.',pct);
    }
    if(progress.progress_state!=='none_reported')
      return base('unavailable','UrBackup progress state is inconsistent.');
  }
  if(history){
    if(history.api_version!=='v1'||history.source!=='urbackup_status_and_lastacts'||
      history.scope!=='selected_client_recent_file_activity_only'||history.data_simulated!==false||
      history.client_id!==clientId||history.client_name!==clientName||
      history.backup_integrity_verified!==false||history.restore_verified!==false||
      history.credentials_stored!==false||!Number.isSafeInteger(history.observed_epoch)||
      Math.abs(now-history.observed_epoch)>120)
      return base('unavailable','UrBackup history response could not be verified.');
    if(history.last_file_backup_epoch!==null&&
       Number.isSafeInteger(history.last_file_backup_epoch)&&
       history.last_file_backup_epoch>=startedAt-60&&
       history.last_file_backup_epoch<=now+60){
      if(history.last_file_status==='reported_ok'&&history.last_file_issue_count===0){
        return base('provider_recent_record','UrBackup reports a recent successful file backup. This does not independently prove that the requested job completed, nor verify a restore.');
      }
      if(history.last_file_status==='reported_not_ok'||
         (typeof history.last_file_issue_count==='number'&&history.last_file_issue_count>0))
        return base('provider_problem','UrBackup reports a recent file backup with errors or warnings. Investigate logs before trusting it.');
    }
  }
  if(progress)
    return base('no_action_reported','No active file-backup action reported. It may be queued, finished or failed; inspect UrBackup history.');
  return base('awaiting_observation','Start an approved backup to observe reported progress.');
}
