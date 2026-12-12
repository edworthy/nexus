import {afterEach, describe, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor, within} from '@testing-library/react';
import MaintenancePage from '../src/MaintenancePage';
import {api, type MaintenanceReply, type Me} from '../src/api';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const owner:Me={username:'owner',role:'owner',csrf:'csrf-fixture',expires:Math.floor(Date.now()/1000)+3600};
function report(blockers:string[]=[]):MaintenanceReply {
  return {ok:true,hostname:'fixture',job:null,maintenance:{version:2,state:'completed',stage:'complete',message:'Indexes refreshed',checked_epoch:Math.floor(Date.now()/1000),reboot_required:true,workload_blockers:blockers,plan:{source:'nexus_apt_simulation_v2',data_simulated:false,operation:'upgrade',plan_id:'a'.repeat(32),expires_epoch:Math.floor(Date.now()/1000)+300,blockers:[],rows:[{action:'install',package:'example',old:'1',new:'2',arch:'amd64'}]}}};
}
function mount(me=owner,blocked:string[]=[]){
  vi.spyOn(api,'maintenanceStatus').mockResolvedValue(report(blocked));
  vi.spyOn(api,'setupStatus').mockRejectedValue(new Error('fixture has no optional components'));
  const request=vi.spyOn(api,'setupAction').mockResolvedValue({ok:true,job:{action:'system-update-check',state:'running',started:1,message:'accepted'}});
  render(<MaintenancePage me={me} onApplications={()=>{}} onVMs={()=>{}} onBackups={()=>{}} onStorage={()=>{}} onSetup={()=>{}}/>);
  return request;
}
describe('Native maintenance',()=>{
  it('checks and previews with one click and no password',async()=>{
    const request=mount();
    await screen.findByText('Indexes refreshed');
    fireEvent.click(screen.getByRole('button',{name:'Check for updates'}));
    await waitFor(()=>expect(request).toHaveBeenCalledWith('csrf-fixture','system-update-check',{},'','CHECK FOR SYSTEM UPDATES'));
    await waitFor(()=>expect((screen.getByRole('button',{name:'Review dependency repair'}) as HTMLButtonElement).disabled).toBe(false),{timeout:4000});
    fireEvent.click(screen.getByRole('button',{name:'Review dependency repair'}));
    await waitFor(()=>expect(request).toHaveBeenCalledWith('csrf-fixture','system-update-review',{operation:'repair'},'','REVIEW PACKAGE TRANSACTION'));
    expect(screen.queryByLabelText(/password/i)).toBeNull();
  });
  it('requires backup confirmation before applying a reviewed transaction',async()=>{
    const request=mount();
    await screen.findByRole('table',{name:'Reviewed package transaction'});
    fireEvent.click(screen.getByRole('button',{name:'Apply reviewed full upgrade'}));
    const panel=screen.getByRole('region',{name:'Confirm server action'});
    const button=within(panel).getByRole('button',{name:'Apply reviewed full upgrade'}) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.click(within(panel).getByRole('checkbox'));
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    await waitFor(()=>expect(request).toHaveBeenCalledWith('csrf-fixture','system-update-apply',{plan_id:'a'.repeat(32),backup_confirmed:'true'},'','APPLY REVIEWED TRANSACTION'));
  });
  it('keeps active workloads blocked and checks available',async()=>{
    mount(owner,['urbackupsrv.service is active']);
    await screen.findByText('Prepare a maintenance window');
    expect((screen.getByRole('button',{name:'Reboot server'}) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole('button',{name:'Apply reviewed full upgrade'}) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole('button',{name:'Check for updates'}) as HTMLButtonElement).disabled).toBe(false);
  });
  it('does not expose maintenance to a viewer',()=>{
    const request=mount({...owner,role:'viewer'});
    expect(screen.queryByRole('button',{name:'Check for updates'})).toBeNull();
    expect(request).not.toHaveBeenCalled();
    expect(api.maintenanceStatus).not.toHaveBeenCalled();
  });
});
