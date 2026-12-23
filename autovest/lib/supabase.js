import {createClient} from '@supabase/supabase-js';
// Server routes only.
export function db(){
  const {SUPABASE_URL:u,SUPABASE_SERVICE_ROLE_KEY:k}=process.env;
  return u&&k?createClient(u,k,{auth:{persistSession:false}}):null;
}
