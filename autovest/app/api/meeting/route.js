import {createHash,timingSafeEqual} from 'node:crypto';
import {ROLES} from '../../../lib/data';
const hash=v=>createHash('sha256').update(v||'').digest();
export async function POST(req){
  const b=await req.json().catch(()=>({}));
  const topic=String(b.topic||'').trim().slice(0,500), zh=b.lang==='zh';
  const who=ROLES.filter(r=>Array.isArray(b.ids)&&b.ids.includes(r.id));
  if(!topic||!who.length) return Response.json({error:'topic and attendees required'},{status:400});
  const {AI_BASE_URL:url,AI_API_KEY:key,AI_MODEL:model,APP_ACCESS_CODE:code}=process.env;
  if(!(url&&key&&model)) return Response.json({simulated:true,text:who.map(r=>zh
    ?`${r.zh}：关于“${topic}”，请先核实数据、明确风险上限，仅做模拟交易。`
    :`${r.en}: On “${topic}”, verify the data, set a risk limit, and test on paper only.`).join('\n\n')});
  if(!code||!timingSafeEqual(hash(req.headers.get('x-access-code')),hash(code)))
    return Response.json({error:'Wrong or missing access code / 访问码错误'},{status:401});
  try{
    const res=await fetch(`${url.replace(/\/$/,'')}/chat/completions`,{method:'POST',signal:AbortSignal.timeout(30000),
      headers:{'content-type':'application/json',authorization:`Bearer ${key}`},
      body:JSON.stringify({model,max_tokens:1200,messages:[
        {role:'system',content:`Simulate a short investment committee meeting in ${zh?'Chinese':'English'}. Speakers: ${who.map(r=>r.en).join(', ')}. One short paragraph each. You have no live market data; do not invent figures. Paper trading only; not financial advice.`},
        {role:'user',content:topic}]})});
    if(!res.ok) throw new Error(res.status);
    const text=(await res.json()).choices?.[0]?.message?.content;
    if(!text) throw new Error('empty');
    return Response.json({simulated:false,text});
  }catch{return Response.json({error:'AI provider request failed / AI 服务请求失败'},{status:502});}
}
