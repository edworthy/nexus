import {describe,expect,it} from 'vitest';
import {assessFirstFileBackup,type FileClientObservation} from '../src/windowsFirstBackup';

const now=1796500000;
const linux:FileClientObservation={
  id:31,name:'DebianLab',online:true,
  last_file_backup_epoch:now-200,file_status:'reported_ok'
};

describe('Alpha3-48 Linux first-backup status',()=>{
  it('requests Linux selection instead of inventing an OS from the provider',()=>{
    const observation=assessFirstFileBackup(null,now,now,'linux');
    expect(observation.state).toBe('not_selected');
    expect(observation.title).toBe('Select your Linux test computer');
    expect(observation.providerReportedBackup).toBe(false);
    expect(observation.restoreVerified).toBe(false);
  });
  it('explains offline and unknown Linux client connectivity',()=>{
    expect(assessFirstFileBackup({...linux,online:false},now,now,'linux').nextStep)
      .toMatch(/Linux computer/);
    expect(assessFirstFileBackup({...linux,online:null},now,now,'linux').nextStep)
      .toMatch(/Linux client/);
  });
  it('does not convert UrBackup-reported success into verified recovery',()=>{
    const observation=assessFirstFileBackup(linux,now,now,'linux');
    expect(observation.state).toBe('reported_backup');
    expect(observation.providerReportedBackup).toBe(true);
    expect(observation.restoreVerified).toBe(false);
    expect(observation.nextStep).toMatch(/Restore a disposable test file/);
  });
  it('requires a fresh status snapshot and refuses an unknown or failed file backup',()=>{
    expect(assessFirstFileBackup(linux,now-2000,now,'linux').state).toBe('snapshot_old');
    expect(assessFirstFileBackup({...linux,file_status:'reported_not_ok'},now,now,'linux').state)
      .toBe('provider_warning');
    expect(assessFirstFileBackup({...linux,file_status:'unknown'},now,now,'linux').state)
      .toBe('provider_unknown');
  });
  it('preserves the existing Windows workflow by default',()=>{
    expect(assessFirstFileBackup(null,now,now).title).toBe('Select your Windows test computer');
    expect(assessFirstFileBackup({...linux,online:false},now,now).nextStep)
      .toMatch(/Windows computer/);
  });
});
