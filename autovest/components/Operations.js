'use client';
import {DEPTS,ROLES} from '../lib/data';
import LocalStatus from './LocalStatus';
import {projectEmployees,summarizeEmployees} from '../lib/operations.mjs';

const STATES={
  RUNNING:['Meeting request in progress','会议请求处理中'],
  REPORT_READY:['Meeting report returned','会议报告已返回'],
  SCRIPT_READY:['Demo script returned','模拟脚本已返回'],
  TRUNCATED:['Report truncated','报告已截断'],
  FAILED:['Meeting request failed','会议请求失败'],
  IDLE:['No active task','暂无执行任务'],
  DISABLED:['Inactive','已停用'],
  UNCONFIGURED:['Role not configured','尚未配置职责']
};
const TONES={RUNNING:'running',REPORT_READY:'done',SCRIPT_READY:'done',TRUNCATED:'warn',FAILED:'warn',IDLE:'idle',DISABLED:'idle',UNCONFIGURED:'warn'};
const time=v=>Number.isFinite(v)?new Date(v).toLocaleString():'—';
export default function Operations({staff,activity,t,go}){
  const rows=projectEmployees(staff,ROLES,activity),counts=summarizeEmployees(rows);
  const groups=[...Object.entries(DEPTS),['unassigned',['Unassigned','未分配部门']]];
  const keys=new Set(Object.keys(DEPTS));
  return <section className="operations" aria-label={t('Company operations','公司运营总控')}>
    <div className="operations-heading"><div><h2>{t('Company operations','公司运营总控')}</h2>
      <p>{t('Web meeting activity in this browser session. The local OpenD engine is separate and not synced.','当前浏览器内的网页会议活动；本地 OpenD 引擎尚未同步至云端。')}</p></div>
      <button onClick={()=>go('meet')}>{t('Meeting room','前往会议室')}</button></div>
    <div className="ops-metrics">
      {[[t('Employees','员工总数'),counts.total],[t('Active','在岗'),counts.active],[t('In meeting','会议处理中'),counts.running],[t('Report returned','报告已返回'),counts.report],[t('Needs attention','需要处理'),counts.attention]].map(([label,n])=><div key={label}><span>{label}</span><b>{n}</b></div>)}
    </div>
    <div className="ops-session" role="status" aria-live="polite">
      <strong>{activity?t(...(STATES[activity.status]||STATES.IDLE)):t('No meeting started in this session','本次会话尚未启动会议')}</strong>
      {activity&&<span>{t('Started','开始时间')} {time(activity.startedAt)}{activity.endedAt?' · '+t('Ended','结束时间')+' '+time(activity.endedAt):''}{activity.saved===true?' · '+t('Report saved','报告已保存'):activity.saved===false?' · '+t('Report not saved','报告未保存'):''}</span>}
      <small>{t('One shared Claude request produces the meeting report; it does not verify that each role ran independently.','会议由一次共享 Claude 请求生成报告，不代表各角色独立运行或已完成个人任务。')}</small>
    </div>
    <div className="ops-departments">
      {groups.map(([id,name])=>{const members=rows.filter(r=>(keys.has(r.department)?r.department:'unassigned')===id);if(!members.length)return null;
        return <article className="ops-department" key={id}>
          <div className="ops-dept-head"><h3>{t(...name)}</h3><span>{members.filter(r=>r.active).length}/{members.length} {t('active','在岗')}</span></div>
          {members.map(r=><div className="ops-person" key={r.id}><div className="ops-identity"><strong>{t(r.en||r.name||'Employee',r.zh||r.name||'员工')}</strong><small>{r.name||r.id}{!r.active&&r.status==='RUNNING'?' · '+t('Now inactive','现已停用'):''}</small></div><span className={'ops-state '+(TONES[r.status]||'idle')}>{t(...(STATES[r.status]||STATES.IDLE))}</span></div>)}
        </article>})}
    </div>
    <LocalStatus t={t}/>
    <div className="ops-link"><a href="/mobile-office.html">{t('View local workflow and 3D office demo','查看本地工作流程及 3D 办公室演示')}</a><a href="/mobile-office.html#approval-center">{t('Chairman approval center (demo)','董事长审批中心（演示）')}</a><a href="/mobile-office.html#daily-operations">{t('Daily operations report (demo)','每日运营报告（演示）')}</a><a href="/mobile-office.html#attention-center">{t('Chairman attention center (demo)','董事长提醒中心（演示）')}</a><span>{t('Synthetic preview; no account connection','合成演示，未连接账户')}</span></div>
  </section>;
}
