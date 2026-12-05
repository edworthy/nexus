/** A browser-only comparison of two disposable files, not restore provenance. */
export type RestoreComparison = {
  state: 'matching_bytes' | 'different_bytes';
  sourceSha256: string | null;
  restoredSha256: string | null;
  bytes: number;
  localBytesCompared: boolean;
  backupProvenanceVerified: false;
  serverChanges: false;
};

const LIMIT = 16 * 1024 * 1024;

function hex(buffer: ArrayBuffer): string {
  if(buffer.byteLength !== 32) throw new Error('Unexpected SHA-256 digest');
  return Array.from(new Uint8Array(buffer), byte=>byte.toString(16).padStart(2,'0')).join('');
}

export async function compareRestoredFiles(
  source: Pick<File,'size'|'arrayBuffer'>,
  restored: Pick<File,'size'|'arrayBuffer'>,
  digest: (data: ArrayBuffer) => Promise<ArrayBuffer> =
    data => crypto.subtle.digest('SHA-256', data)
): Promise<RestoreComparison> {
  if(source===restored) throw new Error('Choose separate original and restored files');
  if(!Number.isSafeInteger(source.size) || !Number.isSafeInteger(restored.size) ||
     source.size < 1 || restored.size < 1 ||
     source.size > LIMIT || restored.size > LIMIT)
    throw new Error('Test files must be between 1 byte and 16 MiB');

  if(source.size !== restored.size)
    return {state:'different_bytes',sourceSha256:null,restoredSha256:null,
      bytes:0,localBytesCompared:false,backupProvenanceVerified:false,serverChanges:false};

  const [sourceData, restoredData] = await Promise.all([
    source.arrayBuffer(), restored.arrayBuffer()
  ]);
  if(sourceData.byteLength !== source.size || restoredData.byteLength !== restored.size)
    throw new Error('Selected test file changed during comparison');
  const [sourceSha256, restoredSha256] = await Promise.all([
    digest(sourceData).then(hex), digest(restoredData).then(hex)
  ]);
  return {
    state:sourceSha256===restoredSha256?'matching_bytes':'different_bytes',
    sourceSha256,restoredSha256,bytes:source.size,localBytesCompared:true,
    backupProvenanceVerified:false,serverChanges:false
  };
}
