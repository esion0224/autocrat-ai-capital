'use client';
import {useEffect,useState} from 'react';
import dynamic from 'next/dynamic';
import {ROLES,PRICES,START_CASH} from '../lib/data';
import {equity} from '../lib/risk';
import {Org,Manage} from '../components/Team';
import {Trading,Risk} from '../components/Trading';
import Meeting from '../components/Meeting';
import Market from '../components/Market';
import Operations from '../components/Operations';
const Office3D=dynamic(()=>import('../components/Office3D'),{ssr:false});
const TABS={dash:['Dashboard','总览'],org:['Org chart','组织架构'],team:['Employees','员工管理'],market:['Market intelligence','市场情报'],meet:['Meeting room','AI 会议室'],trade:['Paper trading','模拟交易'],risk:['Risk controls','风控'],office:['3D office','3D 办公室'],settings:['Settings','设置']};
const INIT={lang:'zh',staff:ROLES,book:{cash:START_CASH,pos:{},log:[]},prices:PRICES,limits:{maxOrder:10000,maxPct:25,maxLoss:5000,kill:false}};
export default function Page(){
  const [s,setS]=useState(INIT),[tab,setTab]=useState('dash'),[ready,setReady]=useState(false),[status,setStatus]=useState(null),[meetingActivity,setMeetingActivity]=useState(null);
  useEffect(()=>{try{const v=JSON.parse(localStorage.getItem('autovest'));if(v)setS({...INIT,...v});}catch{}setReady(true);
    fetch('/api/status').then(r=>r.json()).then(setStatus).catch(()=>{});},[]);
  useEffect(()=>{if(ready){try{localStorage.setItem('autovest',JSON.stringify(s));}catch{}document.documentElement.lang=s.lang;}},[s,ready]);
  const t=(en,zh)=>s.lang==='zh'?zh:en;
  const set=k=>v=>setS(p=>({...p,[k]:v}));
  const tick=()=>set('prices')(Object.fromEntries(Object.entries(s.prices).map(([k,p])=>[k,Math.round(p*(1+(Math.random()-.5)*.06)*100)/100])));
  if(!ready) return <main>Loading / 加载中…</main>;
  const eq=equity(s.book,s.prices);
  return <>
    <header><strong>AUTOVEST AI CAPITAL</strong><button onClick={()=>set('lang')(s.lang==='zh'?'en':'zh')}>{t('中文','English')}</button></header>
    <div className="banner">{t('Trading uses simulated data. Market research is separate. Live trading is disabled.','交易使用模拟数据；市场研究独立显示。实盘交易已禁用。')}</div>
    <nav>{Object.entries(TABS).map(([k,v])=><button key={k} aria-current={tab===k?'page':undefined} onClick={()=>setTab(k)}>{t(...v)}</button>)}</nav>
    <main><h1>{t(...TABS[tab])}</h1>
      {tab==='dash'&&<><Operations staff={s.staff} activity={meetingActivity} t={t} go={setTab}/><div className="stats">
        <div>{t('Simulated equity','模拟总权益')}<b>${eq.toFixed(2)}</b></div>
        <div>{t('Simulated profit / loss','模拟盈亏')}<b>${(eq-START_CASH).toFixed(2)}</b></div>
        <div>{t('Active employees','在岗员工')}<b>{s.staff.filter(x=>x.active).length}</b></div>
        <div>{t('Paper orders','模拟订单')}<b>{s.book.log.length}</b></div></div></>}
      {tab==='org'&&<Org staff={s.staff} t={t}/>}
      {tab==='team'&&<Manage staff={s.staff} setStaff={set('staff')} reset={()=>set('staff')(ROLES)} t={t}/>}
      {tab==='market'&&<Market t={t}/>}
      <div hidden={tab!=='meet'}><Meeting staff={s.staff} t={t} lang={s.lang} onActivity={setMeetingActivity}/></div>
      {tab==='trade'&&<Trading book={s.book} setBook={set('book')} prices={s.prices} tick={tick} limits={s.limits} t={t}/>}
      {tab==='risk'&&<Risk limits={s.limits} setLimits={set('limits')} t={t}/>}
      {tab==='office'&&<><section className="card"><a href="/mobile-office.html" style={{display:'inline-block',padding:'12px',color:'#e6c078',border:'1px solid #e6c078',borderRadius:10}}>{t('Open mobile office (synthetic demo)','打开手机版办公室（合成演示）')}</a></section><Office3D staff={s.staff} t={t}/></>}
      {tab==='settings'&&<section className="card">
        <p>{t('Keys are set in Vercel environment variables and stay on the server.','密钥在 Vercel 环境变量中设置，仅保存在服务器。')}</p>
        {[['ai',t('AI provider','AI 服务')],['accessCode',t('Access code','访问码')],['supabase',t('Supabase connection','Supabase 连接')]].map(([k,l])=><p key={k}>{l}: <b>{status?.[k]?t('Ready','就绪'):t('Not configured','未配置')}</b></p>)}
        <p>{t('Portfolio and watchlist are browser-local; new meetings are stored in Supabase when configured.','模拟持仓及自选股保存在浏览器；新会议在配置后保存至 Supabase。')}</p></section>}
    </main></>;
}


