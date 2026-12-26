import {authorized,reply} from '../../../lib/phase2.js';
import {db} from '../../../lib/supabase.js';
export const dynamic='force-dynamic';
export async function GET(req){
  if(!authorized(req))return reply({error:'UNAUTHORIZED'},401);
  try{
    const client=db();if(!client)return reply({error:'DATABASE_REQUIRED'},503);
    const {data,error}=await client.from('av_meetings').select('id,created_at,topic,symbol,participants,model,report,stop_reason,input_tokens,output_tokens,context').order('created_at',{ascending:false}).limit(20);
    return error?reply({error:'HISTORY_MIGRATION_REQUIRED'},503):reply({meetings:data});
  }catch{return reply({error:'HISTORY_UNAVAILABLE'},503);}
}
