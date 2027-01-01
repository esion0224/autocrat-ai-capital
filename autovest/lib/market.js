import {annualFact,quoteData,safeLink,reserve} from './phase2.js';
const FIN='https://finnhub.io/api/v1';
async function get(url,headers={}){
  const r=await fetch(url,{headers,signal:AbortSignal.timeout(12000),cache:'no-store',redirect:'error'});
  if(!r.ok) throw new Error('UPSTREAM_'+r.status);
  return r.json();
}
async function fin(client,path,params){
  if(process.env.FINNHUB_PERSONAL_USE!=='true'||!process.env.FINNHUB_API_KEY)throw new Error('FINNHUB_SETUP_REQUIRED');
  await reserve(client,'finnhub_day',1,200,86400);
  await reserve(client,'finnhub_min',1,30,60);
  const x=await get(FIN+path+'?'+new URLSearchParams(params),{'X-Finnhub-Token':process.env.FINNHUB_API_KEY.trim()});
  if(x?.error)throw new Error('FINNHUB_UNAVAILABLE');
  return x;
}
export async function searchMarket(client,q){
  const x=await fin(client,'/search',{q,exchange:'US'});
  return (x.result||[]).filter(x=>/^[A-Z][A-Z0-9.-]{0,9}$/.test(x.symbol||'')&&/Common Stock|ETP|ETF/i.test(x.type||'')).slice(0,12).map(x=>({symbol:x.symbol,name:String(x.description||'').slice(0,180),type:x.type}));
}
async function financials(client,symbol){
  const ua=process.env.SEC_USER_AGENT?.trim();
  if(!ua||!ua.includes('@'))throw new Error('SEC_SETUP_REQUIRED');
  await reserve(client,'sec_min',1,20,60);
  const map=await get('https://www.sec.gov/files/company_tickers.json',{'User-Agent':ua});
  const company=Object.values(map).find(x=>x.ticker===symbol||x.ticker===symbol.replace('.','-'));
  if(!company)throw new Error('SEC_SYMBOL_NOT_FOUND');
  const cik=String(company.cik_str).padStart(10,'0');
  await reserve(client,'sec_min',1,20,60);
  const source='https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json';
  const x=await get(source,{'User-Agent':ua});
  const f=x.facts?.['us-gaap'];
  return {source,company:company.title,metrics:{
    revenue:annualFact(f,['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet'],'USD'),
    netIncome:annualFact(f,['NetIncomeLoss','ProfitLoss'],'USD'),
    eps:annualFact(f,['EarningsPerShareDiluted'],'USD/shares'),
    operatingCashFlow:annualFact(f,['NetCashProvidedByUsedInOperatingActivities'],'USD')
  }};
}
async function news(client,symbol){
  const end=new Date(),start=new Date(end.getTime()-7*86400000);
  const x=await fin(client,'/company-news',{symbol,from:start.toISOString().slice(0,10),to:end.toISOString().slice(0,10)});
  return (Array.isArray(x)?x:[]).filter(row=>Number.isFinite(row.datetime)&&row.datetime>0&&safeLink(row.url)).sort((a,b)=>b.datetime-a.datetime).slice(0,5).map(row=>({headline:String(row.headline||'').slice(0,220),source:String(row.source||'').slice(0,80),url:safeLink(row.url),publishedAt:new Date(row.datetime*1000).toISOString()}));
}
const capture=async(fn)=>{try{return {data:await fn()};}catch(e){return {error:/^(UPSTREAM_\d+|[A-Z_]+)$/.test(e.message)?e.message:'DATA_UNAVAILABLE'};}};
export async function marketSnapshot(client,symbol,{forAI=false,quoteOnly=false}={}){
  // Only send Finnhub content to a model if the operator has confirmed provider permission.
  const allow=!forAI||process.env.FINNHUB_AI_SHARE_ALLOWED==='true';
  const withheld={error:'FINNHUB_AI_SHARING_NOT_AUTHORIZED'};
  const [quote,articles,financial]=await Promise.all([
    allow?capture(async()=>{const q=quoteData(await fin(client,'/quote',{symbol}));if(!q)throw new Error('QUOTE_UNAVAILABLE');return q;}):withheld,
    quoteOnly?{error:'NOT_REQUESTED'}:allow?capture(()=>news(client,symbol)):withheld,
    quoteOnly?{error:'NOT_REQUESTED'}:capture(()=>financials(client,symbol))
  ]);
  return {symbol,retrievedAt:new Date().toISOString(),quote,articles,financial};
}
