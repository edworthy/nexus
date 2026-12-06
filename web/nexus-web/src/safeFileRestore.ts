/** Alpha3-56: local-only safety checks for an assisted UrBackup download.
 * This module NEVER calls UrBackup's server-side restore action.
 */
export type RestorePlan = {
  selectedClient: string;
  backupVersionLabel: string;
  downloadedFilename: string;
  destinationRule: 'new-separate-folder-no-overwrite';
  originVerifiedByOperator: false;
  restoreVerified: false;
};

export function verifiedUrBackupLink(raw: string): string | null {
  if(raw.length < 9 || raw.length > 512 || raw.trim()!==raw ||
     /[\u0000-\u001f\u007f\\]/.test(raw) || /%(?:2f|5c|2e)/i.test(raw))return null;
  try{
    const url = new URL(raw);
    if(url.protocol!=='https:' || !url.hostname || url.username ||
       url.password || url.search || url.hash ||
       url.hostname==='localhost' || url.hostname==='127.0.0.1' ||
       url.pathname.includes('//') || /%(?:2f|5c|2e)/i.test(url.pathname) ||
       url.pathname.split('/').includes('..'))return null;
    // URL cannot be used for a remote API request: navigation only.
    return url.href;
  }catch{return null;}
}

export function safeRestorePlan(client: string, version: string,
                                filename: string): RestorePlan | null {
  if(!client || client.length>100 ||
     !/^[A-Za-z0-9][A-Za-z0-9 :._-]{0,79}$/.test(version) ||
     !filename || filename.length>255 || filename==='.' ||
     filename==='..' || filename.startsWith('.') ||
     /[\/\\\u0000-\u001f\u007f]/.test(filename))return null;
  return {
    selectedClient:client,
    backupVersionLabel:version,
    downloadedFilename:filename,
    destinationRule:'new-separate-folder-no-overwrite',
    originVerifiedByOperator:false,
    restoreVerified:false,
  };
}
