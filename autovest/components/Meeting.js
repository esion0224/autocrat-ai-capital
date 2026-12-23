'use client';
import {useState} from 'react';
import {ROLES} from '../lib/data';
export default function Meeting({staff,t,lang}){
  const [topic,setTopic]=useState(''),[code,setCode]=useState(''),[skip,setSkip]=useState([]),[out,setOut]=useState(null),[busy,setBusy]=useState(false);
  const pool=ROLES.filter(r=>staff.find(s=>s.id===r.id)?.active);
  const ids=pool.map(r=>r.id).filter(id=>!skip.includes(id));
  async function run(){
    setBusy(true);setOut(null);
    try{const res=await fetch('/api/meeting',{method:'POST',headers:{'content-type':'application/json','x-access-code':code},body:JSON.stringify({topic,ids,lang})});
      setOut(await res.json());}catch{setOut({error:t('Network error. Try again.','网络错误，请重试。')});}
    setBusy(false);
  }
  return <section>
    <textarea rows="3" maxLength="500" value={topic} onChange={e=>setTopic(e.target.value)} placeholder={t('Meeting topic','会议议题')}/>
    <div className="chips">{pool.map(r=><label key={r.id}><input type="checkbox" checked={!skip.includes(r.id)} onChange={()=>setSkip(skip.includes(r.id)?skip.filter(x=>x!==r.id):[...skip,r.id])}/> {t(r.en,r.zh)}</label>)}</div>
    <input type="password" value={code} onChange={e=>setCode(e.target.value)} placeholder={t('Access code (for real AI only)','访问码（仅真实 AI 需要）')}/>
    <button disabled={busy||!topic.trim()||!ids.length} onClick={run}>{busy?t('Meeting in progress…','会议进行中…'):t('Start meeting','开始会议')}</button>
    {out&&<div className="card">{out.error?<p>{out.error}</p>:<><mark>{out.simulated?t('Simulated script, not AI','模拟脚本，非 AI 生成'):t('AI-generated, not financial advice','AI 生成，非投资建议')}</mark><p className="pre">{out.text}</p></>}</div>}
  </section>;
}
