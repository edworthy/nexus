import { describe, expect, it } from 'vitest';
import { compareRestoredFiles } from '../src/restoreComparison';

function disposable(bytes: number[]) {
  return {size:bytes.length,arrayBuffer:async()=>Uint8Array.from(bytes).buffer};
}
async function fakeDigest(data:ArrayBuffer):Promise<ArrayBuffer> {
  const out=new Uint8Array(32);
  new Uint8Array(data).forEach((byte,index)=>{
    out[index%32]=(out[index%32]+byte*(index+1))%256;
  });
  return out.buffer as ArrayBuffer;
}

describe('local disposable Windows restore-file comparison',()=>{
  it('compares two distinct files by local bytes without asserting backup provenance',async()=>{
    const result=await compareRestoredFiles(disposable([1,2,3]),disposable([1,2,3]),fakeDigest);
    expect(result.state).toBe('matching_bytes');
    expect(result.sourceSha256).toHaveLength(64);
    expect(result.sourceSha256).toBe(result.restoredSha256);
    expect(result.bytes).toBe(3);
    expect(result.localBytesCompared).toBe(true);
    expect(result.backupProvenanceVerified).toBe(false);
    expect(result.serverChanges).toBe(false);
  });
  it('reports different bytes even at the same file size',async()=>{
    const result=await compareRestoredFiles(disposable([1,2,3]),disposable([1,2,4]),fakeDigest);
    expect(result.state).toBe('different_bytes');
    expect(result.sourceSha256).not.toBe(result.restoredSha256);
  });
  it('refuses to claim equality without reading different-sized files',async()=>{
    const source=disposable([1,2,3]);
    const other=disposable([1,2]);
    const result=await compareRestoredFiles(source,other,fakeDigest);
    expect(result.state).toBe('different_bytes');
    expect(result.localBytesCompared).toBe(false);
    expect(result.sourceSha256).toBeNull();
  });
  it('rejects empty, oversized, same-object and mutating inputs',async()=>{
    const original=disposable([1,2]);
    await expect(compareRestoredFiles(original,original,fakeDigest)).rejects.toThrow();
    await expect(compareRestoredFiles(disposable([]),original,fakeDigest)).rejects.toThrow();
    await expect(compareRestoredFiles({size:17*1024*1024,arrayBuffer:original.arrayBuffer},original,fakeDigest)).rejects.toThrow();
    await expect(compareRestoredFiles({size:2,arrayBuffer:async()=>Uint8Array.from([1]).buffer},
      original,fakeDigest)).rejects.toThrow();
  });
  it('refuses non-SHA-256 output lengths',async()=>{
    await expect(compareRestoredFiles(disposable([1]),disposable([1]),
      async()=>new ArrayBuffer(5))).rejects.toThrow();
  });
});
