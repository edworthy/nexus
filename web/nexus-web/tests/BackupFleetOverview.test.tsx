import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import BackupFleetOverview from '../src/BackupFleetOverview';
import type {UrBackupClientsReply} from '../src/api';

afterEach(()=>{cleanup();vi.restoreAllMocks();});
const recent=Math.floor(Date.now()/1000)-100;
const status:UrBackupClientsReply={
  api_version:'v1',source:'urbackup_authenticated_status_api',
  scope:'local_urbackup_status_only',data_simulated:false,
  authenticated:true,observed_epoch:recent,client_count:2,
  credentials_stored:false,client_ips_included:false,
  restore_verified:false,privileged_actions:false,note:'Unverified observations',
  clients:[{
    id:4,name:'Workstation A',online:true,
    last_file_backup_epoch:recent-100,last_image_backup_epoch:null,
    file_status:'reported_ok',image_status:'unknown'
  },{
    id:5,name:'Workstation B',online:false,
    last_file_backup_epoch:null,last_image_backup_epoch:null,
    file_status:'unknown',image_status:'unknown'
  }]
};

describe('Alpha3-45 computer backup overview panel',()=>{
  it('does not invent counts before an authenticated read',()=>{
    const pick=vi.fn();
    render(<BackupFleetOverview report={null} selectedClientId="" onSelectClient={pick}/>);
    expect(screen.getByText(/No client health or backup success is inferred/)).toBeTruthy();
    expect(screen.queryByLabelText('Backup overview counts')).toBeNull();
    expect(screen.queryByRole('button',{name:/Inspect Workstation/})).toBeNull();
    expect(pick).not.toHaveBeenCalled();
  });

  it('summarizes actual UrBackup observations and selects one computer for drilldown',()=>{
    const pick=vi.fn();
    const view=render(<BackupFleetOverview report={status}
      selectedClientId="" onSelectClient={pick}/>);
    expect(screen.getByText('2 UrBackup clients reported')).toBeTruthy();
    const counters=screen.getByLabelText('Backup overview counts');
    expect(within(counters).getAllByText('1')).toHaveLength(2);
    const observations=screen.getByLabelText('UrBackup client status observations');
    expect(within(observations).getByText('Workstation A')).toBeTruthy();
    expect(within(observations).getByText('Workstation B')).toBeTruthy();
    expect(within(observations).getByText(/Recent · provider reported/)).toBeTruthy();
    expect(within(observations).getByText(/Client reported offline/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Inspect Workstation B'}));
    expect(pick).toHaveBeenCalledWith('5');
    view.rerender(<BackupFleetOverview report={status}
      selectedClientId="5" onSelectClient={pick}/>);
    expect(screen.getByRole('button',{name:'Selected Workstation B'})).toBeTruthy();
    expect(screen.getByText(/not independent verification of file integrity/)).toBeTruthy();
  });

  it('invalidates old observations and disables stale drilldown',()=>{
    const old={...status,observed_epoch:recent-3600,
      clients:status.clients.map(client=>({
        ...client,
        last_file_backup_epoch:client.last_file_backup_epoch===null?null:client.last_file_backup_epoch-3600
      }))};
    const pick=vi.fn();
    render(<BackupFleetOverview report={old} selectedClientId="" onSelectClient={pick}/>);
    expect(screen.getByText(/All client classifications are unverified/)).toBeTruthy();
    expect((screen.getByRole('button',{name:'Inspect Workstation A'}) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole('button',{name:'Inspect Workstation B'}) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getAllByText(/Snapshot outdated/)).toHaveLength(2);
    expect(pick).not.toHaveBeenCalled();
  });

  it('fails closed when the provider supplies inconsistent data',()=>{
    const pick=vi.fn();
    render(<BackupFleetOverview report={{...status,client_count:3}}
      selectedClientId="" onSelectClient={pick}/>);
    expect(screen.getByRole('alert').textContent).toContain('Client status could not be trusted');
    expect(screen.queryByLabelText('UrBackup client status observations')).toBeNull();
    expect(screen.queryByText('Workstation A')).toBeNull();
  });
});
