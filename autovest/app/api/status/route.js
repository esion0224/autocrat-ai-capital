import {db} from '../../../lib/supabase';
export const dynamic='force-dynamic';
export async function GET(){
  const e=process.env, c=db();
  let supabase=false;
  if(c){const {error}=await c.from('employees').select('id').limit(1);supabase=!error;}
  return Response.json({ai:!!(e.AI_BASE_URL&&e.AI_API_KEY&&e.AI_MODEL),accessCode:!!e.APP_ACCESS_CODE,supabase});
}
