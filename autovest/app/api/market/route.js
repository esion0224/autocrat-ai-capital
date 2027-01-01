import {authorized,reply,symbolOf} from '../../../lib/phase2.js';
import {db} from '../../../lib/supabase.js';
import {marketSnapshot,searchMarket} from '../../../lib/market.js';
export const runtime='nodejs';
export const maxDuration=60;
export async function POST(req){
  if(!authorized(req))return reply({error:'UNAUTHORIZED'},401);
  const b=await req.json().catch(()=>null);
  if(!b)return reply({error:'INVALID_REQUEST'},400);
  try{
    if(b.action==='search'){
      const q=typeof b.query==='string'?b.query.trim().slice(0,60):'';
      if(!q)return reply({error:'INVALID_QUERY'},400);
      return reply({results:await searchMarket(db(),q)});
    }
    const symbol=symbolOf(b.symbol);
    if(!symbol)return reply({error:'INVALID_SYMBOL'},400);
    return reply(await marketSnapshot(db(),symbol,{quoteOnly:b.action==='quote'}));
  }catch(e){return reply({error:/^[A-Z_0-9]+$/.test(e.message)?e.message:'MARKET_UNAVAILABLE'},503);}
}
