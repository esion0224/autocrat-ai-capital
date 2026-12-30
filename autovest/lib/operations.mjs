// The browser tracks an actual request, not invented per-role execution.
// No topic, access code, report body or account data is retained here.
export function beginMeeting(ids, now=Date.now()) {
  return {status:'RUNNING', ids:[...new Set(ids)], startedAt:now, endedAt:null, saved:null};
}
export function finishMeeting(run, response, httpOK, now=Date.now()) {
  const valid=!!httpOK&&!response?.error&&typeof response?.text==='string'&&response.text.trim().length>0;
  const status=!valid?'FAILED':response.truncated?'TRUNCATED':response.simulated?'SCRIPT_READY':'REPORT_READY';
  return {...run,status,endedAt:now,saved:valid?response.saved===true:null};
}
export function projectEmployees(staff, roles, activity) {
  const configured=Array.isArray(staff)?staff:[];
  const current=new Map(configured.filter(s=>s&&typeof s.id==='string').map(s=>[s.id,s]));
  const known=new Set(roles.map(r=>r.id));
  // Include all built-in roles even if turned off; include future employees too.
  const all=roles.map(r=>({...r,...current.get(r.id),active:current.get(r.id)?.active===true}));
  for(const [id,s] of current)if(!known.has(id))all.push({...s});
  const selected=new Set(activity?.ids||[]);
  return all.map(r=>{
    const supported=known.has(r.id),participated=supported&&selected.has(r.id);
    let status;
    if(participated&&activity?.status==='RUNNING')status='RUNNING';
    else if(!r.active)status='DISABLED';
    else if(!supported)status='UNCONFIGURED';
    else if(participated)status=activity.status;
    else status='IDLE';
    return {...r,active:r.active===true,supported,participated,status};
  });
}
export function summarizeEmployees(employees) {
  return {total:employees.length,active:employees.filter(r=>r.active).length,
    running:employees.filter(r=>r.status==='RUNNING').length,
    report:employees.filter(r=>['REPORT_READY','SCRIPT_READY'].includes(r.status)).length,
    attention:employees.filter(r=>['FAILED','TRUNCATED','UNCONFIGURED'].includes(r.status)).length};
}
