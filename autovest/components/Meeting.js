'use client';
import {useState,useRef} from 'react';
import {beginMeeting,finishMeeting} from '../lib/operations.mjs';
import {ROLES} from '../lib/data';
export default function Meeting({staff,t,lang,onActivity}){
  const [topic,setTopic]=useState(''),[code,setCode]=useState(''),[skip,setSkip]=useState([]),[out,setOut]=useState(null),[busy,setBusy]=useState(false),[symbol,setSymbol]=useState(''),[history,setHistory]=useState(null);
  const requestLock=useRef(false);
  const pool=ROLES.filter(r=>staff.find(s=>s.id===r.id)?.active);
  const ids=pool.map(r=>r.id).filter(id=>!skip.includes(id));
  async function run(){
    if(requestLock.current||busy||!code||!topic.trim()||!ids.length)return;
    requestLock.current=true;setBusy(true);setOut(null);
    const operation=beginMeeting(ids);onActivity?.(operation);
    const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),125000);
    let response=null,httpOK=false;
    try{
      const res=await fetch('/api/meeting',{method:'POST',signal:ctrl.signal,headers:{'content-type':'application/json','x-access-code':code},body:JSON.stringify({topic,ids,lang,symbol:symbol.trim().toUpperCase()})});
      httpOK=res.ok;response=await res.json().catch(()=>({error:t('Invalid meeting response','会议响应格式错误')}));
      if(!httpOK&&!response?.error)response={error:t('Meeting request failed','会议请求失败')};
      setOut(response);
    }catch(e){
      response={error:e?.name==='AbortError'?t('Meeting timed out. Check history before retrying.','会议请求超时，请检查历史后再重试。'):t('Network error. Try again.','网络错误，请重试。')};setOut(response);
    }finally{
      clearTimeout(timer);requestLock.current=false;setBusy(false);onActivity?.(finishMeeting(operation,response,httpOK));
    }
  }
  async function loadHistory(){setBusy(true);try{const r=await fetch('/api/history',{headers:{'x-access-code':code}});setHistory(await r.json());}catch{setHistory({error:'HISTORY_UNAVAILABLE'});}finally{setBusy(false);}}
  return <section>
    <p>{t('One Claude response simulates role viewpoints. No real trades.','单次 Claude 调用模拟各角色观点，不执行真实交易。')}</p>
    <label>{t('Ticker for market context (optional)','关联股票代码（可选）')} <input value={symbol} maxLength={10} placeholder="INTC" onChange={e=>setSymbol(e.target.value)}/></label>
    <textarea rows="3" maxLength="500" value={topic} onChange={e=>setTopic(e.target.value)} placeholder={t('Meeting topic','会议议题')}/>
    <div className="chips">{pool.map(r=><label key={r.id}><input type="checkbox" checked={!skip.includes(r.id)} onChange={()=>setSkip(skip.includes(r.id)?skip.filter(x=>x!==r.id):[...skip,r.id])}/> {t(r.en,r.zh)}</label>)}</div>
    <input type="password" value={code} onChange={e=>setCode(e.target.value)} placeholder={t('Access code (for real AI only)','访问码（仅真实 AI 需要）')}/>
    <button disabled={busy||!code||!topic.trim()||!ids.length} onClick={run}>{busy?t('Meeting in progress…','会议进行中…'):t('Start meeting','开始会议')}</button>
    {out&&<div className="card">{out.error?<p>{out.error}</p>:<><mark>{out.simulated?t('Simulated script, not AI','模拟脚本，非 AI 生成'):t('AI-generated, not financial advice','AI 生成，非投资建议')}</mark>{out.truncated&&<p role="alert">{t("Report truncated by token limit. Narrow the topic or select fewer participants.","报告因输出额度截断，请缩小议题或减少与会人数。")}</p>}<small>{t("Saved to cloud","云端保存")}: {out.saved?t("Yes","成功"):t("No","未保存")} · {t("Tokens","Tokens")}: {out.usage?.input??"—"} / {out.usage?.output??"—"}</small>{out.context&&<details><summary>{t("Source context","来源及时间")}</summary><pre className="pre">{JSON.stringify(out.context,null,2)}</pre></details>}<p className="pre">{out.text}</p></>}</div>}
    <button disabled={!code||busy} onClick={loadHistory}>{t('Meeting history','会议历史')}</button>
    {history&&(history.error?<p>{history.error}</p>:history.meetings?.map(m=><details className="card" key={m.id}><summary>{m.created_at} · {m.symbol||''} · {m.topic}</summary>{m.stop_reason==='max_tokens'&&<mark>{t('Truncated','已截断')}</mark>}<p className="pre">{m.report}</p></details>))}
  </section>;
}


