'use client';
import {useEffect,useRef,useState} from 'react';
import registry from '../lib/role-registry.json';
import {parseStatus,statusFresh,MAX_BYTES,FRESH_MS} from '../lib/status_exchange.mjs';
import {ROLES} from '../lib/data';

const GROUPS=[
 ['EXECUTIVE','CEO office','CEO 办公室'],['RESEARCH','Investment research','投资研究部'],
 ['CONTROL','Risk & compliance','风控合规部'],['TRADING','Paper trading','模拟交易部'],
 ['TECH_DATA','Technology & data','技术数据部']
];
const RULE={APPROVE:['Rule passed','规则通过'],HOLD:['Rule hold','规则暂停'],NO_RECORD:['No review record','无审核记录']};
const ACT={IDLE:['No active model task','模型待命'],RUNNING:['Model request active at export','导出时模型处理中'],
 COMPLETED:['Model completed at export','导出时模型已完成'],FAILED:['Model failed at export','导出时模型失败'],
 INTERRUPTED:['Model interrupted at export','导出时模型中断'],UNAVAILABLE:['Unavailable','不可用']};

export default function LocalStatus({t}){
 const [snapshot,setSnapshot]=useState(null),[error,setError]=useState(false),[now,setNow]=useState(0);
 const seq=useRef(0),input=useRef(null);
 useEffect(()=>{if(!snapshot)return;setNow(Date.now());const timer=setInterval(()=>setNow(Date.now()),5000);return()=>clearInterval(timer);},[snapshot]);
 const fresh=statusFresh(snapshot,now),usable=fresh&&snapshot?.engine==='OBSERVED';
 const rows=new Map((usable?snapshot.roles:[]).map(r=>[r.id,r]));
 const webOnly=ROLES.filter(w=>!registry.roles.some(r=>r.web_id===w.id&&r.relationship==='SHARED'));
 async function load(event){
   const file=event.target.files?.[0],ticket=++seq.current;
   setSnapshot(null);setError(false);
   if(!file)return;
   try{
     if(file.size>MAX_BYTES)throw Error('INVALID_SIZE');
     const text=await file.text(),stamp=Date.now(),data=parseStatus(text,registry,stamp);
     if(seq.current===ticket){setNow(stamp);setSnapshot(data);}
   }catch{if(seq.current===ticket)setError(true);}
   finally{if(seq.current===ticket&&input.current)input.current.value='';}
 }
 function clear(){++seq.current;setSnapshot(null);setError(false);if(input.current)input.current.value='';}
 return <section className="local-status" aria-label={t('Local work status','本地员工工作状态')}>
  <h2>{t('Local work status','本地员工工作状态')}</h2>
  <p>{t('Manual, read-only status file. The file is read inside this browser, not uploaded. No brokerage or trade controls.','手动导入只读状态文件，在本浏览器内读取，不上传云端；不连接券商或下单。')}</p>
  <div className="local-file-row">
   <label htmlFor="local-status-file">{t('Import operations status JSON','导入员工工作状态 JSON')}</label>
   <input id="local-status-file" ref={input} type="file" accept=".json,application/json" onChange={load}/>
   {(snapshot||error)&&<button onClick={clear}>{t('Clear file','清除文件')}</button>}
  </div>
  <div className="ops-session" role="status" aria-live="polite">
   <strong>{error?t('File rejected — use a valid local status export','文件校验失败，请使用有效本地导出文件'):!snapshot?t('Not connected · no file imported','未连接 · 尚未导入文件'):!fresh?t('Status expired · import a new file','状态已过期 · 请重新导入'):!usable?t('Imported snapshot · local engine unavailable','已导入快照 · 本地引擎不可用'):t('Imported snapshot · not a live connection','已导入快照 · 非实时连接')}</strong>
   {snapshot&&<span>{t('Export time','导出时间')} {new Date(snapshot.created_ms).toLocaleString()} · {t('valid for display for three minutes','显示有效期 3 分钟')}</span>}
   {usable&&<span>{t('Last rule meeting','最近规则会议')} {snapshot.meeting_ms?new Date(snapshot.meeting_ms).toLocaleString():'—'} · {t('Unexpired review drafts at export','导出时未过期待审草案')} {snapshot.pending_reviews??'—'}</span>}
   <small>{t('This file is not independently authenticated. It cannot approve a draft, trigger an order or modify employees.','文件来源未经独立认证，不可批准草案、触发订单或修改员工。')}</small>
  </div>
  <details open={!!snapshot} className="local-role-map">
   <summary>{t('14 local roles and web-role relationships','14 个本地岗位及网页职责对应')}</summary>
   <p>{t('Shared role = comparable responsibility; related = different scope. Original web staff and meeting history stay unchanged.','共同岗位表示职责相符；相关岗位表示职责范围不同。原网页员工与会议历史保持不变。')}</p>
   <div className="ops-departments">
    {GROUPS.map(([id,en,zh])=><article key={id} className="ops-department">
     <div className="ops-dept-head"><h3>{t(en,zh)}</h3><span>{registry.roles.filter(r=>r.department===id).length}</span></div>
     {registry.roles.filter(r=>r.department===id).map(r=>{
       const related=ROLES.find(w=>w.id===r.web_id),work=rows.get(r.id);
       const relationship=r.relationship==='SHARED'?t('Shared role','共同岗位'):r.relationship==='RELATED'?t('Related only','仅职责相关'):t('Local only','本地独有');
       return <div key={r.id} className="ops-person"><div className="ops-identity"><strong>{t(r.en,r.zh)}</strong><small>{relationship}{related?' · '+t(related.en,related.zh):''}</small>
        {work&&<small>{t(...ACT[work.activity])}</small>}</div>
        <span className={'ops-state '+(work?.rule==='HOLD'?'warn':work?.rule==='APPROVE'?'done':'idle')}>{work?t(...RULE[work.rule]):t('No current status','无当前状态')}</span></div>
     })}
    </article>)}
   </div>
   <p>{t('Web roles without a shared local match: ','未建立共同岗位关联的原网页员工：')}{webOnly.map(r=>t(r.en,r.zh)).join(' · ')}</p>
  </details>
 </section>;
}
