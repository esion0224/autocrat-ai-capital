const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync(process.argv[2]||'mobile-office.html','utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
assert(html.includes("connect-src 'none'"));
assert(html.includes('data:image/webp;base64,'));
assert(/<button id="enter" disabled>/.test(html));
assert(/<main id="main" hidden>/.test(html));
assert(!/\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|setInterval\s*\(/.test(script));
let operations=[],contextEnabled=true;
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.className='';this.width=0;this.height=0;}
 append(n){this.children.push(n)}
 replaceChildren(){this.children=[]}
 setAttribute(k,v){this[k]=v}
 getContext(){return contextEnabled?context:null}
 getBoundingClientRect(){return {left:0,top:0,width:this.width,height:this.height}}
}
const context=new Proxy({createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData:()=>{},measureText:t=>({width:t.length*7})},{get:(obj,s)=>obj[s]??((...a)=>{operations.push([s,...a])}),set:(obj,s,v)=>{obj[s]=v;return true}});
const ids=['main','lang','status','preview','back','enter','mode','error','mobileNotice','caption','employees','vacancies','boardroom','departments','roster','fallback'];
const nodes=Object.fromEntries(ids.map(k=>[k,new Element(k)]));
nodes.main.hidden=true;nodes.preview.hidden=false;nodes.back.hidden=true;nodes.enter.disabled=true;
const doc={documentElement:{},getElementById:k=>nodes[k],createElement:t=>new Element(t)};
let time=100,frame=null,timer=null;
const root={document:doc,performance:{now:()=>time},requestAnimationFrame:fn=>{frame=fn;return 1},cancelAnimationFrame:()=>{frame=null},setTimeout:fn=>{timer=fn;return 1},clearTimeout:()=>{timer=null},fetch:()=>{throw Error('Network forbidden')},setInterval:()=>{throw Error('Polling forbidden')},console,Date,Math};
vm.createContext(root);vm.runInContext(script,root);
function find(n,p){let a=p(n)?[n]:[];for(let c of n.children)a.push(...find(c,p));return a}
const read=code=>vm.runInContext(code,root);
const click=name=>find(nodes.main,n=>n.tag==='button'&&n.textContent===name)[0].onclick();
assert.equal(nodes.enter.disabled,false);
assert(nodes.main.hidden&&!nodes.preview.hidden);
assert.equal(read('last.source'),'SYNTHETIC_DEMO');
assert.equal(read('Object.keys(last.accounts).length'),0);
assert.equal(read('last.quotes.length'),0);
assert.equal(read('last.analysis.cloud_calls'),0);
nodes.enter.onclick();
assert(!nodes.main.hidden&&nodes.preview.hidden&&!nodes.back.hidden);
assert.equal(find(nodes.main,n=>n.className==='desk').length,14);
const canvas=find(nodes.main,n=>n.className==='office-canvas')[0];
assert.equal(canvas.width,800);assert.equal(canvas.height,567);
assert.equal(read('replayAt'),-1);assert.equal(frame,null);
assert(operations.some(o=>o[0]==='fillText'&&o[1]==='CEO 独立办公室'));
click('旋转 45°');click('放大 / 还原');
nodes.lang.onclick();assert.equal(doc.documentElement.lang,'en');
assert(find(nodes.main,n=>n.tag==='h2'&&n.textContent.includes('Department workflow')).length===1);
click('Replay');assert(frame);time+=10000;frame(time);
assert(operations.some(o=>o[0]==='fillText'&&o[1]==='Briefing'));
click('Simulate activity');assert(timer);assert.equal(read('last.advisory.notes[0].activity'),'RUNNING');
time+=2600;timer();assert.equal(read('last.advisory.notes[0].activity'),'COMPLETED');
nodes.back.onclick();assert(nodes.main.hidden&&!nodes.preview.hidden&&nodes.back.hidden);assert.equal(frame,null);assert.equal(timer,null);
assert.equal(nodes.status.textContent,'');
contextEnabled=false;nodes.enter.onclick();
assert(nodes.main.hidden&&!nodes.preview.hidden);
assert(nodes.error.textContent.includes('cannot run 3D'));
contextEnabled=true;nodes.enter.onclick();assert(!nodes.main.hidden&&nodes.preview.hidden);
assert.equal(nodes.error.textContent,'');nodes.back.onclick();
console.log('PASS: no-script image, 14 roles, reduced canvas, manual replay, activity simulation, rotation/zoom, English, safe close, canvas failure fallback, no network');
// The shared dashboard displays worker health when present; the public fixture has none.
read("last.service_health={paper:{state:'STALLED',age_seconds:301,timeout_seconds:300}}");
nodes.enter.onclick();
assert(find(nodes.main,n=>n.textContent.includes('Heartbeat stalled')).length);
assert(find(nodes.main,n=>n.textContent.includes('Stale data is blocked')).length);
nodes.back.onclick();
console.log('PASS: shared dashboard heartbeat timeout and stale-data warning');
// Company overview derives from the exact local meeting and advisory projection.
const ops=()=>find(nodes.main,n=>n.className==='ops-root')[0];
assert(nodes.main.hidden);
nodes.enter.onclick();
assert(ops());
assert.equal(find(ops(),n=>n.className==='ops-dept').length,5);
assert.equal(find(ops(),n=>n.className==='ops-row').length,14);
assert.equal(read('operationsProjection(last).metrics.checked'),14);
assert.equal(read('operationsProjection(last).metrics.held'),7);
read("last.scheduler.status='RECOVERING';last.advisory={status:'LOCAL_ADVISORY_ONLY',notes:[{role:'news',activity:'RUNNING'}]};render()");
assert.equal(read('operationsProjection(last).metrics.running'),0);
assert.equal(read('operationsProjection(last).rows.filter(r=>r.activity==="OFFLINE").length'),14);
read("last.scheduler.status='READY';render()");
assert.equal(read('operationsProjection(last).metrics.running'),0);
read("delete last.service_health;render()");
assert.equal(read('operationsProjection(last).metrics.running'),1);
assert(find(ops(),n=>n.className==='ops-tag RUNNING').length===1);
read("last.advisory.notes=[{role:'news',activity:'COMPLETED'},{role:'cro',activity:'FAILED'}];render()");
assert.equal(read('operationsProjection(last).metrics.completed'),1);
assert.equal(read('operationsProjection(last).metrics.issues'),1);
assert(find(ops(),n=>n.className==='ops-tag COMPLETED').length===1);
assert(find(ops(),n=>n.className==='ops-tag FAILED').length===1);
assert.equal(read('operationsProjection(null).rows.length'),14);
assert.equal(read('operationsProjection(null).metrics.checked'),0);
assert.equal(read('operationsProjection(null).rows.filter(r=>r.activity==="OFFLINE").length'),14);
nodes.back.onclick();
console.log('PASS: 5 groups / all 14 local roles, persisted review votes, live advisory updates, audit failure and unavailable state');
// Public review preview is isolated and does not expose approval actions.
nodes.enter.onclick();
const approval=find(nodes.main,n=>n.className==='approval-center')[0];
assert(approval);
assert.equal(read('last.approvals.drafts.length'),1);
assert.equal(read('last.approvals.policy'),'DECISION_RECORD_ONLY_NO_EXECUTION');
assert.equal(find(approval,n=>n.className==='approval-card').length,1);
assert.equal(find(approval,n=>n.className==='approve-decision'||n.className==='reject-decision').length,0);
assert.equal(read('typeof submitChairmanDecision'),'undefined');
assert(find(approval,n=>n.textContent.includes('preview cannot submit a decision')).length);
nodes.back.onclick();
console.log('PASS: isolated historical synthetic approval draft, no external or local decision action in preview');
nodes.enter.onclick();
read("delete last.service_health;last.scheduler.status='READY';render()");
let daily=()=>find(nodes.main,n=>n.className==='daily-operations')[0];
assert(daily());
assert.equal(find(daily(),n=>n.className==='daily-role').length,14);
assert.equal(read('last.daily_operations.timezone'),'Asia/Singapore');
assert.equal(read('last.daily_operations.days[0].rule_checks'),42);
assert(find(daily(),n=>n.textContent.includes('separate ledger')).length);
let prev=find(daily(),n=>n.tag==='button'&&n.textContent.includes('Previous day'))[0];
prev.onclick();
assert(find(daily(),n=>n.textContent.includes('No recorded cycles')).length);
assert.equal(read('dailyOffset'),1);
read("last.scheduler.status='AUDIT_HALT';render()");
assert.equal(find(daily(),n=>n.className==='daily-role').length,0);
assert(find(daily(),n=>n.textContent.includes('Report unavailable')).length);
nodes.back.onclick();
console.log('PASS: Singapore daily reports, 14 roles, previous date, isolated demo and unavailable state');

nodes.enter.onclick();
read("last.scheduler.status='READY';delete last.service_health;render()");
const attention=()=>find(nodes.main,n=>n.className==='inbox-root')[0];
assert(attention());
assert.equal(read('attentionProjection(last).unread'),1);
assert.equal(read('attentionProjection(last).pending'),1);
assert.equal(find(attention(),n=>n.className==='inbox-event').length,1);
assert.equal(find(attention(),n=>n.className==='inbox-read').length,0);
assert.equal(read('typeof markInboxRead'),'undefined');
read("last.scheduler.status='AUDIT_HALT';render()");
assert.equal(read('attentionProjection(last).pending'),null);
assert.equal(read('attentionProjection(last).unread'),null);
assert(find(attention(),n=>n.className==='inbox-alert'&&n.textContent.includes('Audit integrity failure')).length);
assert.equal(find(attention(),n=>n.className==='inbox-event').length,0);
nodes.back.onclick();
console.log('PASS: synthetic local inbox, live halt overrides, no public read endpoint or push');

assert.equal(read('typeof downloadStatusSnapshot'),'undefined');
nodes.enter.onclick();
assert.equal(find(nodes.main,n=>n.tag==='button'&&n.textContent.includes('Export read-only work status')).length,0);
nodes.back.onclick();
console.log('PASS: static demo has no local export endpoint action');

nodes.enter.onclick();
read("last.scheduler.status='READY';last.advisory={status:'LOCAL_ADVISORY_ONLY',reserved_today:1,notes:[],queue:{meeting_id:last.office.latest.meeting_id,config:'ENABLED',limit:2,remaining:1,backoff_until:1760000000,rows:seats.map(([role])=>({role,state:role==='news'?'FAILED':role==='ceo'?'COOLDOWN':'NOT_CONFIGURED'}))}};render()");
assert.equal(read("operationsProjection(last).rows.find(r=>r.role==='ceo').activity"),'COOLDOWN');
assert.equal(read("activityMap.get('ceo')"),'COOLDOWN');
assert(find(ops(),n=>n.textContent.includes('Failure cooldown until')).length);
assert(find(ops(),n=>n.textContent.includes('UTC daily budget: 1 / 2')).length);
read("last.advisory.queue.meeting_id='old';render()");
assert.equal(read('operationsProjection(last).rows.filter(r=>r.activity==="OFFLINE").length'),14);
nodes.back.onclick();
console.log('PASS: per-role queue, cooldown, remaining budget, 3D projection and superseded queue blocked');
