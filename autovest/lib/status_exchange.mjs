// File exchange contract: entirely in the reader's browser. Never trusted for trading.
export const SCHEMA='AUTOVEST_OPERATION_STATUS_V1';
export const FRESH_MS=180000;
export const MAX_BYTES=8192;
const RULES=new Set(['APPROVE','HOLD','NO_RECORD']);
const ACTIVITIES=new Set(['IDLE','RUNNING','COMPLETED','FAILED','INTERRUPTED','UNAVAILABLE']);
const exact=(o,keys)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const time=v=>Number.isSafeInteger(v)&&v>0;
export function parseStatus(text,registry,now=Date.now()){
 if(typeof text!=='string'||new TextEncoder().encode(text).length>MAX_BYTES)throw Error('INVALID_SIZE');
 const obj=JSON.parse(text),ids=new Set(registry.roles.map(r=>r.id));
 if(!exact(obj,['schema','created_ms','engine','meeting_ms','pending_reviews','roles'])||obj.schema!==SCHEMA||
  !time(obj.created_ms)||obj.created_ms>now+5000||
  !['OBSERVED','UNAVAILABLE'].includes(obj.engine)||
  !(obj.meeting_ms===null||(time(obj.meeting_ms)&&obj.meeting_ms<=obj.created_ms))||
  !(obj.pending_reviews===null||(Number.isInteger(obj.pending_reviews)&&obj.pending_reviews>=0&&obj.pending_reviews<=2))||
  !Array.isArray(obj.roles)||obj.roles.length!==14||ids.size!==14)throw Error('INVALID_STATUS');
 const seen=new Set();
 for(const r of obj.roles){
  if(!exact(r,['id','rule','activity'])||!ids.has(r.id)||seen.has(r.id)||!RULES.has(r.rule)||!ACTIVITIES.has(r.activity))throw Error('INVALID_ROLE');
  seen.add(r.id);
  if((obj.engine==='UNAVAILABLE'||obj.meeting_ms===null)&&(r.rule!=='NO_RECORD'||r.activity!=='UNAVAILABLE'))throw Error('UNAVAILABLE_ROLE');
  if(obj.meeting_ms!==null&&r.rule==='NO_RECORD')throw Error('MISSING_RULE');
 }
 if(obj.engine==='UNAVAILABLE'&&(obj.meeting_ms!==null||obj.pending_reviews!==null))throw Error('UNAVAILABLE_STATUS');
 return obj;
}
export function statusFresh(obj,now=Date.now()){
 return !!obj&&Number.isFinite(now)&&now>=obj.created_ms-5000&&now-obj.created_ms<=FRESH_MS;
}
