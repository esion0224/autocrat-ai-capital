export const LIVE_TRADING=false; // No broker code exists in this project.
export const equity=(s,p)=>s.cash+Object.entries(s.pos).reduce((a,[k,q])=>a+q*p[k],0);
export function checkOrder({symbol,side,qty},s,p,l,start){
  const value=qty*p[symbol], held=s.pos[symbol]||0;
  if(l.kill) return ['Kill switch is on','紧急停止已开启'];
  if(!Number.isInteger(qty)||qty<1) return ['Quantity must be a whole number above 0','数量须为正整数'];
  if(value>l.maxOrder) return ['Order exceeds max order value','超过单笔订单上限'];
  if(side==='sell') return held<qty?['Not enough holdings (no short selling)','持仓不足（禁止卖空）']:null;
  if(value>s.cash) return ['Not enough cash','现金不足'];
  if((held+qty)*p[symbol]>equity(s,p)*l.maxPct/100) return ['Position limit exceeded','超过单一持仓比例上限'];
  if(start-equity(s,p)>=l.maxLoss) return ['Max loss reached: buying blocked','已达最大亏损，禁止买入'];
  return null;
}
