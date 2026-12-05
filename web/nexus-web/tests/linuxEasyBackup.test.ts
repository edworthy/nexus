import {describe,expect,it} from 'vitest';
import {linuxSetupCommand,linuxSetupReadiness,type LinuxSetupObservation} from '../src/linuxEasyBackup';

const base:LinuxSetupObservation={
  serverInstalled:true,serviceActive:true,clientListRead:true,
  clientSelected:true,clientOnline:true,fileBackupEpoch:null
};

describe('Alpha3-49 simple Linux file-backup first-run',()=>{
  it('does not invent connection or backup readiness without evidence',()=>{
    expect(linuxSetupReadiness({...base,serverInstalled:false})).toBe('server_unavailable');
    expect(linuxSetupReadiness({...base,serviceActive:false})).toBe('server_unavailable');
    expect(linuxSetupReadiness({...base,clientListRead:false})).toBe('read_status');
    expect(linuxSetupReadiness({...base,clientSelected:false})).toBe('select_client');
    expect(linuxSetupReadiness({...base,clientOnline:false})).toBe('client_offline');
    expect(linuxSetupReadiness(base)).toBe('connected_unverified');
  });
  it('does not turn a missing or corrupt timestamp into successful backup',()=>{
    expect(linuxSetupReadiness({...base,fileBackupEpoch:0})).toBe('connected_unverified');
    expect(linuxSetupReadiness({...base,fileBackupEpoch:-1})).toBe('connected_unverified');
    expect(linuxSetupReadiness({...base,fileBackupEpoch:Number.NaN})).toBe('connected_unverified');
    expect(linuxSetupReadiness({...base,fileBackupEpoch:1796500000})).toBe('backup_reported');
  });
  it('uses one fixed test-directory command with a single local sudo change',()=>{
    const command=linuxSetupCommand('test');
    expect(command).toContain('mkdir -p "$HOME/NexusBackupTest"');
    expect(command).toContain('sudo urbackupclientctl add-backupdir --path "$HOME/NexusBackupTest"');
    expect(command).toContain('urbackupclientctl list-backupdirs');
    expect(command).toContain('--no-follow-symlinks --one-filesystem');
    expect(command).not.toContain('curl');
    expect(command).not.toContain('wget');
    expect(command).not.toContain('/home/YOUR_USER');
  });
  it('keeps the supported ordinary folder choices limited and quoted',()=>{
    for(const folder of ['documents','pictures'] as const){
      const command=linuxSetupCommand(folder);
      const name=folder==='documents'?'Documents':'Pictures';
      expect(command).toContain('test -d "$HOME/'+name+'"');
      expect(command).toContain('sudo urbackupclientctl add-backupdir --path "$HOME/'+name+'"');
      expect(command).toContain('--no-follow-symlinks --one-filesystem');
      expect(command).not.toContain(' --path /');
      expect(command).not.toContain('rm -');
    }
  });
  it('rejects a forged shell fragment as an unsupported preset',()=>{
    expect(()=>linuxSetupCommand('test; rm -rf /' as 'test')).toThrow('Unrecognised');
  });
});
