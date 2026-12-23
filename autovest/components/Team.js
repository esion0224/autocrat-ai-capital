'use client';
import {DEPTS} from '../lib/data';
export function Org({staff,t}){
  const node=s=><div key={s.id} className={'node'+(s.active?'':' off')}><b>{s.name}</b><small>{t(s.en,s.zh)}</small></div>;
  return <section><div className="top">{staff.filter(s=>s.department==='exec').map(node)}</div>
    <div className="grid">{Object.entries(DEPTS).filter(([k])=>k!=='exec').map(([k,v])=>
      <div className="branch" key={k}><h3>{t(...v)}</h3>{staff.filter(s=>s.department===k).map(node)}</div>)}</div></section>;
}
export function Manage({staff,setStaff,reset,t}){
  const edit=(id,x)=>setStaff(staff.map(s=>s.id===id?{...s,...x}:s));
  const add=()=>setStaff([...staff,{id:'x'+Date.now(),name:'New',en:'Analyst',zh:'分析师',department:'research',active:true}]);
  return <section><button onClick={add}>{t('Add employee','新增员工')}</button> <button onClick={reset}>{t('Restore 14 defaults','恢复默认14人')}</button>
    <div className="grid">{staff.map(s=><div className="card" key={s.id}>
      <input aria-label={t('Name','姓名')} value={s.name} onChange={e=>edit(s.id,{name:e.target.value})}/>
      <small>{t(s.en,s.zh)}</small>
      <select aria-label={t('Department','部门')} value={s.department} onChange={e=>edit(s.id,{department:e.target.value})}>{Object.entries(DEPTS).map(([k,v])=><option key={k} value={k}>{t(...v)}</option>)}</select>
      <label><input type="checkbox" checked={s.active} onChange={e=>edit(s.id,{active:e.target.checked})}/> {t('Active','在岗')}</label>
      {s.id.startsWith('x')&&<button onClick={()=>setStaff(staff.filter(x=>x.id!==s.id))}>{t('Remove','删除')}</button>}
    </div>)}</div></section>;
}
