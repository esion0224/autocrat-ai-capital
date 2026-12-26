'use client';
import {useEffect,useState} from 'react';
const defaults=['INTC','NVDA','AMD','PLTR','RKLB','AVAV'];
const fmt=v=>v==null?'—':Number(v).toLocaleString('en-US',{maximumFractionDigits:2});
export default function Market({t}){
  const [watch,setWatch]=useState(defaults),[code,setCode]=useState(''),[query,setQuery]=useState(''),[results,setResults]=useState([]),[selected,setSelected]=useState('INTC'),[quotes,setQuotes]=useState({}),[data,setData]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  useEffect(()=>{try{const w=JSON.parse(localStorage.getItem('av-watch-v2'));if(Array.isArray(w))setWatch([...new Set(w.filter(x=>typeof x==='string'&&/^[A-Z][A-Z0-9.-]{0,9}$/.test(x)))].slice(0,10));}catch{}},[]);
  function change(w){setWatch(w);try{localStorage.setItem('av-watch-v2',JSON.stringify(w));}catch{}}
  function add(s){s=s.trim().toUpperCase();if(!/^[A-Z][A-Z0-9.-]{0,9}$/.test(s))return setError(t('Invalid ticker','股票代码无效'));if(watch.includes(s))return;if(watch.length>=10)return setError(t('Max 10 stocks','自选股最多10只'));change([...watch,s]);}
  async function call(body){const r=await fetch('/api/market',{method:'POST',headers:{'Content-Type':'application/json','x-access-code':code},body:JSON.stringify(body)});const x=await r.json();if(!r.ok)throw Error(x.error||'REQUEST_FAILED');return x;}
  async function task(fn){setBusy(true);setError('');try{await fn();}catch(e){setError(e.message);}finally{setBusy(false);}}
  const q=data?.quote?.data, f=data?.financial?.data, articles=data?.articles?.data;
  return <section className="market">
    <div className="card"><label>{t('Private access code','私人访问码')}<input type="password" autoComplete="off" value={code} onChange={e=>setCode(e.target.value)}/></label>
    <p>{t('Latest available data, not guaranteed live. Personal research only. No real orders.','最新可用数据，不保证实时。仅个人研究，不执行真实订单。')}</p>
    <div className="market-row"><input aria-label={t('Ticker or company','代码或公司名')} placeholder="INTC / Intel" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={!code||busy||!query.trim()} onClick={()=>task(async()=>setResults((await call({action:'search',query})).results))}>{t('Search','搜索')}</button><button disabled={busy} onClick={()=>add(query)}>{t('Add ticker','添加代码')}</button></div>
    {results.map(r=><div className="market-row" key={r.symbol}><span>{r.symbol} · {r.name}</span><button onClick={()=>add(r.symbol)}>{t('Add','添加')}</button></div>)}</div>
    <h2>{t('Watchlist','自选股')} ({watch.length}/10)</h2>
    <button disabled={!code||busy||!watch.length} onClick={()=>task(async()=>{const next={};for(const s of watch){const x=await call({action:'quote',symbol:s});next[s]=x.quote;setQuotes({...next});}})}>{t('Refresh quotes','刷新行情')}</button>
    <div className="grid">{watch.map(s=><div className="card" key={s}><b>{s}</b><strong className="market-price">{quotes[s]?.data?'$'+fmt(quotes[s].data.price):'—'}</strong><small>{quotes[s]?.data?fmt(quotes[s].data.changePercent)+'% · '+quotes[s].data.asOf:quotes[s]?.error||t('Not loaded','未加载')}</small><div className="market-row"><button disabled={!code||busy} onClick={()=>task(async()=>{setSelected(s);setData(await call({action:'detail',symbol:s}));})}>{t('Research','研究')}</button><button disabled={busy} onClick={()=>change(watch.filter(x=>x!==s))}>{t('Remove','移除')}</button></div></div>)}</div>
    {busy&&<p role="status">{t('Fetching data…','正在读取数据…')}</p>}{error&&<p role="alert">{error}</p>}
    {data&&<><h2>{selected} · {t('Research','研究')}</h2><small>{t('Retrieved','获取时间')} {data.retrievedAt}</small>
    <div className="card"><b>{t('Quote','行情')}</b>{q?<><strong className="market-price">${fmt(q.price)} USD</strong><p>{t('Change','涨跌')} {fmt(q.changePercent)}% · {t('Open','开盘')} {fmt(q.open)} · {t('High','最高')} {fmt(q.high)} · {t('Low','最低')} {fmt(q.low)} · {t('Previous close','前收')} {fmt(q.previousClose)}</p><small>{q.source} · {q.asOf} · {t('Real-time not guaranteed; volume unavailable','不保证实时；成交量暂不可用')}</small></>:<p>{data.quote.error}</p>}</div>
    <div className="card"><b>{t('Company news · last 7 days','公司新闻 · 最近7天')}</b>{articles?.length?articles.map((n,i)=><article key={i}><a href={n.url} target="_blank" rel="noreferrer">{n.headline}</a><small>{n.source} · {n.publishedAt}</small></article>):<p>{data.articles.error||t('No results','暂无结果')}</p>}</div>
    <div className="card"><b>{t('Annual filings · SEC EDGAR','年度财报 · SEC EDGAR')}</b>{f?<>{Object.entries(f.metrics).map(([k,v])=><div key={k}><b>{({revenue:t('Revenue','营收'),netIncome:t('Net income','净利润'),eps:t('Diluted EPS','稀释每股收益'),operatingCashFlow:t('Operating cash flow','经营现金流')})[k]}</b><p>{v?fmt(v.value)+' '+v.unit+' · '+v.periodEnd+' · '+t('Filed','披露')+' '+v.filed:'—'}</p></div>)}<a href={f.source} target="_blank" rel="noreferrer">SEC Company Facts</a></>:<p>{data.financial.error}</p>}</div></>}
  </section>;
}
