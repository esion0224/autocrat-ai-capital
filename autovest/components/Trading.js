'use client';
import {useState} from 'react';
import {checkOrder,equity} from '../lib/risk';
import {PRICES,START_CASH} from '../lib/data';
const $=n=>'$'+n.toLocaleString('en-US',{maximumFractionDigits:2});
export function Trading({book,setBook,prices,tick,limits,t}){
  const [symbol,setSymbol]=useState('SIM-TECH'),[qty,setQty]=useState(10),[msg,setMsg]=useState('');
  function order(side){
    const o={symbol,side,qty:Number(qty)}, err=checkOrder(o,book,prices,limits,START_CASH);
    if(err) return setMsg(t(...err));
    const d=side==='buy'?o.qty:-o.qty;
    setBook({cash:book.cash-d*prices[symbol],pos:{...book.pos,[symbol]:(book.pos[symbol]||0)+d},log:[{...o,price:prices[symbol],at:new Date().toLocaleString()},...book.log].slice(0,50)});
    setMsg(t('Paper order filled','模拟订单已成交'));
  }
  return <section><div className="stats"><div>{t('Equity','总权益')}<b>{$(equity(book,prices))}</b></div><div>{t('Cash','现金')}<b>{$(book.cash)}</b></div></div>
    <table><tbody>{Object.keys(PRICES).map(k=><tr key={k}><td>{k}</td><td>{$(prices[k])}</td><td>{t('Held','持有')} {book.pos[k]||0}</td></tr>)}</tbody></table>
    <select value={symbol} onChange={e=>setSymbol(e.target.value)}>{Object.keys(PRICES).map(k=><option key={k}>{k}</option>)}</select>
    <input type="number" min="1" step="1" aria-label={t('Quantity','数量')} value={qty} onChange={e=>setQty(e.target.value)}/>
    <button onClick={()=>order('buy')}>{t('Paper buy','模拟买入')}</button> <button onClick={()=>order('sell')}>{t('Paper sell','模拟卖出')}</button> <button onClick={tick}>{t('Move simulated prices','变动模拟价格')}</button>
    <p role="status">{msg}</p>
    <ul>{book.log.map((l,i)=><li key={i}>{l.at}: {l.side==='buy'?t('Buy','买入'):t('Sell','卖出')} {l.qty} {l.symbol} @ {$(l.price)}</li>)}</ul></section>;
}
export function Risk({limits,setLimits,t}){
  const num=(k,label)=><label key={k}>{label}<input type="number" min="0" value={limits[k]} onChange={e=>setLimits({...limits,[k]:Math.max(0,Number(e.target.value))})}/></label>;
  return <section className="card">{num('maxOrder',t('Max order value ($)','单笔订单上限（$）'))}{num('maxPct',t('Max position (% of equity)','单一持仓上限（%）'))}{num('maxLoss',t('Max loss from starting capital ($)','相对初始资金最大亏损（$）'))}
    <label><input type="checkbox" checked={limits.kill} onChange={e=>setLimits({...limits,kill:e.target.checked})}/> {t('Kill switch: block all paper orders','紧急停止：拦截全部模拟订单')}</label></section>;
}
