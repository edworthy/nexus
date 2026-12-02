import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import App from '../src/App';
import { api, ApiError, type Me } from '../src/api';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const owner:Me={username:'TestOwner',role:'owner',csrf:'test-csrf',expires:1796220000};
function loggedIn(me:Me=owner){
  vi.spyOn(api,'status').mockResolvedValue({setup_required:false,https:true,remote_access:false});
  vi.spyOn(api,'me').mockResolvedValue(me);
  vi.spyOn(api,'capabilities').mockResolvedValue({api_version:'v1',data:[
    {id:'core',name:'Nexus Core',state:'ready_local_api',description:'Test core',actions_enabled:false,data_verified:true},
    {id:'recovery',name:'Network Recovery',state:'detected_unverified',description:'Not proven',actions_enabled:false,data_verified:false},
    {id:'backup',name:'UrBackup',state:'not_integrated',description:'Not yet',actions_enabled:false,data_verified:false},
    {id:'storage',name:'Drive Extender',state:'not_integrated',description:'Not yet',actions_enabled:false,data_verified:false}
  ]});
}
describe('connected Glass Console',()=>{
  it('never treats an unconfigured first-run server as a signed-in user',async()=>{
    vi.spyOn(api,'status').mockResolvedValue({setup_required:true,https:true,remote_access:false});
    render(<App/>);
    expect(await screen.findByText('Set up your Nexus.')).toBeTruthy();
    expect(screen.getByText('sudo nexus-auth-setup')).toBeTruthy();
    expect(screen.queryByText('Your server, clearly.')).toBeNull();
  });
  it('requires login when there is no authenticated cookie',async()=>{
    vi.spyOn(api,'status').mockResolvedValue({setup_required:false,https:true,remote_access:false});
    vi.spyOn(api,'me').mockRejectedValue(new ApiError(401,'authentication_required'));
    render(<App/>);
    expect(await screen.findByText('Welcome home.')).toBeTruthy();
    expect(screen.queryByText('Your server, clearly.')).toBeNull();
  });
  it('shows actual provider states, never sample healthy backups',async()=>{
    loggedIn();render(<App/>);
    expect(await screen.findByText('Your server, clearly.')).toBeTruthy();
    await waitFor(()=>expect(screen.getAllByText('Not integrated').length).toBeGreaterThan(0));
    expect(screen.getAllByText('Detected · not recovery-tested').length).toBeGreaterThan(0);
    expect(screen.queryByText('Last backup succeeded')).toBeNull();
    expect(screen.getByText('No sample throughput is presented as live traffic.',{exact:false})).toBeTruthy();
  });
  it('restricts owner management to owner accounts',async()=>{
    loggedIn({...owner,role:'viewer'});render(<App/>);
    expect(await screen.findByText('Your server, clearly.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/User accounts/}));
    expect(await screen.findByText('Access restricted')).toBeTruthy();
    expect(screen.queryByText('Add a viewer')).toBeNull();
  });
  it('fails closed when Core is unavailable',async()=>{
    loggedIn();vi.spyOn(api,'capabilities').mockRejectedValue({status:503});render(<App/>);
    expect(await screen.findByText('Your server, clearly.')).toBeTruthy();
    expect(await screen.findByText('Nexus Core is unavailable. No module status can be verified.')).toBeTruthy();
    expect(screen.getByText('No verified Core capabilities available. Check the local service and refresh.')).toBeTruthy();
  });
});
