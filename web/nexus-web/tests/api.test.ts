import { describe, expect, it, vi, afterEach } from 'vitest';
import { api, ApiError, confidence, capabilityLabel, type Capability } from '../src/api';

afterEach(()=>vi.unstubAllGlobals());
const status=(state:string,verified=false):Capability=>({id:'core',name:'Core',state,description:'status',actions_enabled:false,data_verified:verified});
describe('truthful capability states',()=>{
  it('does not present detected recovery as verified',()=>{
    expect(confidence(status('detected_unverified'))).toBe('unverified');
    expect(capabilityLabel(status('detected_unverified'))).toContain('not recovery-tested');
  });
  it('unknown and absent providers are never healthy',()=>{
    expect(confidence(undefined)).toBe('unknown');
    expect(confidence(status('not_integrated'))).toBe('unavailable');
    expect(confidence(status('ready_local_api',false))).not.toBe('available');
    expect(confidence(status('ready_local_api',true))).toBe('available');
  });
});
describe('local API safety',()=>{
  it('only uses same-origin cookies and fixed relative paths',async()=>{
    const mocked=vi.fn().mockResolvedValue(new Response(JSON.stringify({setup_required:false,https:true,remote_access:false}),{status:200,headers:{'Content-Type':'application/json'}}));
    vi.stubGlobal('fetch',mocked);
    await api.status();
    expect(mocked).toHaveBeenCalledWith('/api/v1/auth/status',expect.objectContaining({credentials:'same-origin',redirect:'error',cache:'no-store'}));
  });
  it('includes CSRF for sensitive requests and never sends a bearer token',async()=>{
    const mocked=vi.fn().mockResolvedValue(new Response('{"status":"logged_out"}',{status:200}));
    vi.stubGlobal('fetch',mocked);
    await api.logout('one-time-csrf');
    const opts=mocked.mock.calls[0][1];
    expect(opts.headers['X-CSRF-Token']).toBe('one-time-csrf');
    expect(opts.headers.Authorization).toBeUndefined();
    expect(opts.method).toBe('POST');
  });
  it('rejects unsafe viewer names before dispatch',async()=>{
    const mocked=vi.fn();vi.stubGlobal('fetch',mocked);
    await expect(api.revokeViewer('csrf','../../root')).rejects.toBeInstanceOf(ApiError);
    expect(mocked).not.toHaveBeenCalled();
  });
  it('fails closed on non-json/unauthorised responses',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('{"error":"authentication_required"}',{status:401})));
    await expect(api.me()).rejects.toMatchObject({status:401,code:'authentication_required'});
  });
});
