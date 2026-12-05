// Node 22 native tests for pure live-readings presentation, no React or browser.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { addHostPoint, trendPath, observedPercent, gpuKey, buildLabel, cpuTeam } from '../src/hostReadings.ts';

const at = Date.parse('2026-12-05T16:00:00Z');
const gpu = {device:'card0',vendor_id:'0x1002',device_id:'0x1636',status:'available',usage_percent:23};
function sample(seconds,value,status='available') {
  return {source:'linux_kernel_read_only',scope:'nexus_host_only',data_simulated:false,
    sampled_at:new Date(at+seconds*1000).toISOString(),cpu:{status,usage_percent:value},
    memory:{status:'available',usage_percent:42},root_filesystem:{status:'available',usage_percent:73},graphics:[gpu]};
}

test('zero is measured, unknown and invalid percentages are not zero',()=>{
  assert.equal(observedPercent(0,'available'),0);
  for(const value of [null,undefined,-1,101,NaN,Infinity]) assert.equal(observedPercent(value,'available'),null);
  assert.equal(observedPercent(10,'warming_up'),null);
});
test('one real sample has no invented trend',()=>{
  const points=addHostPoint([],sample(0,8));
  assert.equal(trendPath(points,'cpu'),'');
  assert.equal(points[0].values[gpuKey(gpu)],23);
});
test('two measured samples produce an actual line',()=>{
  const points=addHostPoint(addHostPoint([],sample(0,0)),sample(5,100));
  assert.equal(trendPath(points,'cpu'),'M3.00 29.00 L93.00 3.00');
});
test('missing counter breaks a segment',()=>{
  let points=addHostPoint([],sample(0,10));
  points=addHostPoint(points,sample(5,null,'unavailable'));
  points=addHostPoint(points,sample(10,20));
  assert.equal(trendPath(points,'cpu'),'');
});
test('long time gaps are not connected',()=>{
  const points=addHostPoint(addHostPoint([],sample(0,5)),sample(25,20));
  assert.equal(trendPath(points,'cpu'),'');
});
test('duplicates, bounded history and clock rollback',()=>{
  let points=[];
  for(let i=0;i<100;i++)points=addHostPoint(points,sample(i*5,25));
  assert.equal(points.length,25);
  assert.equal(points.at(-1).at-points[0].at,120000);
  assert.equal(addHostPoint(points,sample(495,88)),points);
  assert.equal(addHostPoint(points,sample(2,7)).length,1);
});
test('simulated, missing or invalid-timestamp samples clear history',()=>{
  const points=addHostPoint([],sample(0,5));
  assert.deepEqual(addHostPoint(points,{...sample(5,20),data_simulated:true}),[]);
  assert.deepEqual(addHostPoint(points,null),[]);
  assert.deepEqual(addHostPoint(points,{...sample(5,20),sampled_at:'invalid'}),[]);
});
test('build label uses only the observed installed package version',()=>{
  const actual={source:'dpkg_database',status:'installed',package:'nexus-suite',version:'0.1.0~alpha3-42'};
  assert.equal(buildLabel(actual),'0.1.0~alpha3-42');
  assert.equal(buildLabel({...actual,package:'nexus-web',version:'0.1.0-14'}),'Glass 0.1.0-14');
  assert.equal(buildLabel({...actual,status:'unavailable'}),'Build unavailable');
  assert.equal(buildLabel({...actual,source:'hardcoded'}),'Build unavailable');
  assert.equal(buildLabel({...actual,version:'<not a version>'}),'Build unavailable');
  assert.equal(buildLabel(null),'Build unavailable');
});

test('CPU team comes only from the observed vendor, not a guessed model',()=>{
  assert.deepEqual(cpuTeam('AMD'),{name:'Team Red',vendor:'AMD',tone:'red'});
  assert.deepEqual(cpuTeam('Intel'),{name:'Team Blue',vendor:'Intel',tone:'blue'});
  for(const value of [null,undefined,'NVIDIA','AuthenticAMD','GenuineIntel','amd','AMD Ryzen 5 4600H',{}]) assert.equal(cpuTeam(value),null);
});
