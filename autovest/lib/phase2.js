import {createHash,timingSafeEqual} from 'node:crypto';
export const symbolOf = v => typeof v==='string' && /^[A-Z][A-Z0-9.-]{0,9}$/.test(v.trim().toUpperCase()) ? v.trim().toUpperCase() : null;
export const digest = v => createHash('sha256').update(v || '').digest();
export function authorized(req, code=process.env.APP_ACCESS_CODE){
  return !!code && timingSafeEqual(digest(req.headers.get('x-access-code')),digest(code));
}
export function reply(body,status=200){return Response.json(body,{status,headers:{'Cache-Control':'no-store'}});}
export function boundedInt(v,fallback,max){const n=Number(v);return Number.isSafeInteger(n)&&n>0?Math.min(n,max):fallback;}
export async function reserve(client,kind,units,limit,windowSeconds){
  if(!client) throw new Error('DATABASE_REQUIRED');
  const {data,error}=await client.rpc('av_reserve_budget',{p_kind:kind,p_units:units,p_limit:limit,p_window:windowSeconds});
  if(error) throw new Error('BUDGET_MIGRATION_REQUIRED');
  if(data!==true) throw new Error('BUDGET_LIMIT');
}
export function quoteData(v){
  if(!v || !Number.isFinite(v.c)||v.c<=0||!Number.isFinite(v.t)||v.t<=0||v.t> Date.now()/1000+300) return null;
  const n=x=>Number.isFinite(x)?x:null;
  return {price:v.c,change:n(v.d),changePercent:n(v.dp),open:n(v.o),high:n(v.h),low:n(v.l),previousClose:n(v.pc),asOf:new Date(v.t*1000).toISOString(),source:'Finnhub',currency:'USD',delay:'Not guaranteed real-time'};
}
export function annualFact(facts,tags,unit){
  for(const tag of tags){
    const rows=facts?.[tag]?.units?.[unit]||[];
    const valid=rows.filter(x=>x.form==='10-K'&&x.fp==='FY'&&x.start&&x.end&&x.filed&&Number.isFinite(x.val)&&((Date.parse(x.end)-Date.parse(x.start))/86400000)>=330&&((Date.parse(x.end)-Date.parse(x.start))/86400000)<=400);
    valid.sort((a,b)=>b.end.localeCompare(a.end)||b.filed.localeCompare(a.filed));
    if(valid[0]){const x=valid[0];return {value:x.val,unit,periodStart:x.start,periodEnd:x.end,filed:x.filed,tag,accession:x.accn};}
  }
  return null;
}
export function safeLink(v){try{const u=new URL(v);return u.protocol==='https:'?u.href:null;}catch{return null;}}
