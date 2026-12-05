import type { HostTelemetry, GraphicsReading } from './api';

export type HostPoint = {at:number;values:Record<string,number|null>};
const WINDOW_MS=120000;
const MAX_POINTS=25;

export function observedPercent(value:number|null|undefined,status:string|undefined):number|null {
  return status==='available'&&typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=100?value:null;
}
export const gpuKey=(gpu:GraphicsReading)=>'gpu:'+gpu.device+':'+gpu.vendor_id+':'+gpu.device_id;

export function addHostPoint(history:HostPoint[],metrics:HostTelemetry|null):HostPoint[] {
  if(!metrics||metrics.source!=='linux_kernel_read_only'||metrics.scope!=='nexus_host_only'||metrics.data_simulated!==false)return [];
  const at=Date.parse(metrics.sampled_at);
  if(!Number.isFinite(at))return [];
  const last=history[history.length-1];
  if(last&&at===last.at)return history;
  const values:Record<string,number|null>={
    cpu:observedPercent(metrics.cpu?.usage_percent,metrics.cpu?.status),
    memory:observedPercent(metrics.memory?.usage_percent,metrics.memory?.status),
    storage:observedPercent(metrics.root_filesystem?.usage_percent,metrics.root_filesystem?.status)
  };
  for(const gpu of Array.isArray(metrics.graphics)?metrics.graphics:[])values[gpuKey(gpu)]=observedPercent(gpu.usage_percent,gpu.status);
  const previous=last&&at>last.at?history.filter(p=>at-p.at<=WINDOW_MS):[];
  return [...previous,{at,values}].slice(-MAX_POINTS);
}

// Render only adjacent real samples. Missing readings and long gaps break a
// segment; one sample never becomes an invented line. Fixed 0–100% y axis.
export function trendPath(history:HostPoint[],key:string):string {
  if(history.length<2)return '';
  const first=history[0].at,last=history[history.length-1].at;
  if(last<=first)return '';
  const x=(at:number)=>3+90*(at-first)/(last-first);
  const y=(v:number)=>29-26*v/100;
  let previous:HostPoint|undefined,commands:string[]=[];
  for(const point of history){
    const v=point.values[key];
    if(typeof v!=='number'||!Number.isFinite(v)||v<0||v>100){previous=undefined;continue;}
    if(previous&&point.at-previous.at<=20000){
      const p=previous.values[key] as number;
      commands.push('M'+x(previous.at).toFixed(2)+' '+y(p).toFixed(2)+' L'+x(point.at).toFixed(2)+' '+y(v).toFixed(2));
    }
    previous=point;
  }
  return commands.join(' ');
}

export function buildLabel(value:unknown):string {
  if(!value||typeof value!=='object')return 'Build unavailable';
  const r=value as Record<string,unknown>;
  if(r.source!=='dpkg_database'||r.status!=='installed'||typeof r.version!=='string'||!/^\d[\w.+:~-]{0,95}$/.test(r.version))return 'Build unavailable';
  if(r.package==='nexus-suite')return r.version;
  if(r.package==='nexus-web')return 'Glass '+r.version;
  return 'Build unavailable';
}

/** Server team is based only on the observed processor vendor. */
export function cpuTeam(vendor:unknown):{name:string;vendor:'AMD'|'Intel';tone:'red'|'blue'}|null {
  if(vendor==='AMD')return {name:'Team Red',vendor:'AMD',tone:'red'};
  if(vendor==='Intel')return {name:'Team Blue',vendor:'Intel',tone:'blue'};
  return null;
}
