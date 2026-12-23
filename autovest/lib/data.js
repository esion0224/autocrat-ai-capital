export const DEPTS={exec:['Executive','管理层'],research:['Research','研究部'],invest:['Investment','投资部'],risk:['Risk & Compliance','风控合规'],ops:['Operations','运营部']};
const r=(id,en,zh,department,name)=>({id,en,zh,department,name,active:true});
export const ROLES=[
r('ceo','Chief Executive','首席执行官','exec','Atlas'),
r('cio','Chief Investment Officer','首席投资官','invest','Vega'),
r('macro','Macro Economist','宏观经济学家','research','Mira'),
r('equity','Equity Analyst','股票分析师','research','Orion'),
r('quant','Quant Researcher','量化研究员','research','Kepler'),
r('news','News & Sentiment Analyst','舆情分析师','research','Echo'),
r('pm','Portfolio Manager','投资组合经理','invest','Sol'),
r('trader','Paper Trader','模拟交易员','invest','Dash'),
r('cro','Chief Risk Officer','首席风险官','risk','Aegis'),
r('comp','Compliance Officer','合规官','risk','Lex'),
r('audit','Internal Auditor','内部审计','risk','Iris'),
r('coo','Chief Operating Officer','首席运营官','ops','Nova'),
r('data','Data Engineer','数据工程师','ops','Byte'),
r('report','Reporting Specialist','报告专员','ops','Quill')];
export const START_CASH=100000;
export const PRICES={'SIM-TECH':120,'SIM-BANK':48,'SIM-ENERGY':76,'SIM-HEALTH':94};
