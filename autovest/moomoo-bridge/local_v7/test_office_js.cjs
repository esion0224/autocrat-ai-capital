const fs=require('fs'),vm=require('vm'),assert=require('assert');
const content=fs.readFileSync('office_preview_v78.html','utf8');
const script=content.match(/<script>([\s\S]*?)<\/script>/)[1];
let operations=[];
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.className='';this.width=0;this.height=0;}
 append(n){this.children.push(n)}
 replaceChildren(){this.children=[]}
 setAttribute(k,v){this[k]=v}
 getContext(){return context}
 getBoundingClientRect(){return {left:0,top:0,width:this.width,height:this.height}}
}
const context=new Proxy({createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData:()=>{},measureText:t=>({width:t.length*7})},{get:(obj,s)=>obj[s]??((...a)=>{operations.push([s,...a])}),set:(obj,s,v)=>{obj[s]=v;return true}});
const nodes={main:new Element('main'),lang:new Element('button'),status:new Element('p')};
const doc={documentElement:{},getElementById:k=>nodes[k],createElement:t=>new Element(t)};
const root={clearTimeout,document:doc,fetch:()=>{throw Error('Offline preview made network request')},setInterval:()=>{throw Error('Unexpected network polling')},console,Date,Math};
vm.createContext(root);vm.runInContext(script,root);
function find(n,p){let a=p(n)?[n]:[];for(let c of n.children)a.push(...find(c,p));return a}
// V7.18: dedicated synthetic preview must show real fixture ledger fills,
// never treat approval draft or model activity as a completed fill.
assert(find(nodes.main,n=>n.className==='approval-center execution-center').length===1);
const execPanel=find(nodes.main,n=>n.className==='approval-center execution-center')[0];
assert(find(execPanel,n=>n.textContent.includes('Synthetic execution test')||n.textContent.includes('合成测试成交')).length);
assert(find(execPanel,n=>n.textContent==='Paper buy'||n.textContent==='模拟买入').length===1);
assert(find(execPanel,n=>n.textContent==='Paper sell'||n.textContent==='模拟卖出').length===1);
console.log('PASS: paper execution view displays committed fixture buy/sell records');
// Receipt display is historical, not a fill or live order permission.
vm.runInContext("var savedDraft=JSON.stringify(last.approvals.drafts[0]);last.approvals.drafts[0].status='APPROVE';last.approvals.drafts[0].rehearsal={status:'SHADOW_CHECK_PASSED'};render()",root);
assert(find(nodes.main,n=>n.textContent.includes('实际模拟成交：0 · 券商订单：0')).length===1);
vm.runInContext("last.approvals.drafts[0]=JSON.parse(savedDraft);render()",root);
console.log('PASS: approval receipt distinguished from executions');
assert.equal(nodes.main.children.filter(n=>n.className==='chair-pane'&&!n.hidden).length,1);
vm.runInContext("switchChairTab('staff');render()",root);
assert.equal(vm.runInContext("activeChairTab",root),'staff');
assert.equal(vm.runInContext("chairPanes.staff.hidden",root),false);
vm.runInContext("switchChairTab('home')",root);
assert.equal(find(nodes.main,n=>n.className==='desk').length,14);
assert.equal(find(nodes.main,n=>n.className==='office-canvas').length,1);
assert(operations.some(o=>o[0]==='fillText'&&o[1]==='CEO 独立办公室'));
assert(operations.some(o=>o[0]==='fillText'&&o[1]==='风控合规部'));
const office=()=>find(nodes.main,n=>n.className==='office-detail')[0];
const desk=find(nodes.main,n=>n.className==='desk').find(n=>n.children[0].textContent==='风控官');
desk.onclick();assert(office().children[0].textContent.includes('CRO'));
const rotate=find(nodes.main,n=>n.tag==='button'&&n.textContent==='旋转 45°')[0];
const old=JSON.stringify(operations.slice(-100));operations=[];rotate.onclick();assert.notEqual(JSON.stringify(operations.slice(-100)),old);
nodes.lang.onclick();assert.equal(doc.documentElement.lang,'en');
assert(find(nodes.main,n=>n.tag==='h2'&&n.textContent.includes('Department workflow')).length===1);
console.log('PASS: isolated static preview; 14 desks, canvas calls, selection, rotation, language; no polling');
assert(find(nodes.main,n=>n.textContent.includes('Effective · SG')).length);
assert(find(nodes.main,n=>n.textContent.includes('12-29 22:30 → 12-30 05:00')).length);
let now=100,frame;
root.performance={now:()=>now};
root.requestAnimationFrame=fn=>{frame=fn;return 1};
root.cancelAnimationFrame=()=>{frame=null};
const click=name=>find(nodes.main,n=>n.tag==='button'&&n.textContent===name)[0].onclick();
const read=code=>vm.runInContext(code,root);
const points=t=>read('seats.map((s,i)=>travel(journey(i),'+t+'))');
const unique=t=>new Set(points(t).map(p=>p.join(':'))).size;
assert.equal(unique(0),14);assert.equal(unique(1),14);
for(let i=0;i<14;i++){
 const path=read('journey('+i+')');
 assert(path.every(([x,y],j)=>!j||path[j-1][0]===x||path[j-1][1]===y));
 assert(path.at(-1)[0]>685&&path.at(-1)[1]<260);
}
click('Replay');assert(frame);now+=10000;operations=[];frame(now);
assert(operations.some(o=>o[0]==='fillText'&&o[1]==='Briefing'));
const start=read('replayAt');read('render()');assert.equal(start,read('replayAt'));
click('Pause / resume');assert.equal(read('pausedAt'),now);now+=3000;
click('Pause / resume');assert.equal(read('replayAt'),start+3000);
now+=10000;operations=[];frame(now);
assert(operations.some(o=>o[0]==='fillText'&&o[1]==='Desks'));
read('last.office.latest=null;render()');assert.equal(read('replayAt'),-1);
console.log('PASS: 14 unique routes, timed meeting, refresh, pause, return to desks, idle');
assert.equal(read('seats.length'),14);
assert.equal(read('reserved.length'),8);
assert.equal(read('new Set([...reserved,...seats].map(s=>s.slice(1).join())).size'),22);
assert.equal(read('new Set(boardSeats.map(p=>p.join())).size'),22);
assert(read('seats.every((s,i)=>boardSeats.some(b=>b.join()===journey(i).at(-1).join()))'));
assert(read('reserved.every(([r])=>!(r in employeeNames))'));
assert.equal(find(nodes.main,n=>n.className==='desk').length,14);
console.log('PASS: 14 staffed, 8 reserved, 22 conference chairs, no extra votes');
const cv=find(nodes.main,n=>n.className==='office-canvas')[0];
cv.clientWidth=cv.width;cv.clientHeight=cv.height;
const drag=(dx,dy)=>{
 cv.onpointerdown({clientX:100,clientY:100});
 cv.onpointermove({clientX:100+dx,clientY:100+dy});
 frame(++now);
 cv.onpointerup({clientX:100+dx,clientY:100+dy});
};
click('Reset');
const before=cv.engine.project(100,100,100);
drag(80,35);
assert.notDeepEqual(cv.engine.project(100,100,100),before);
const [tx,ty]=cv.engine.project(794,411,69);
cv.onpointerdown({clientX:tx,clientY:ty});cv.onpointerup({clientX:tx,clientY:ty});
assert.equal(read('officeSelection'),'cro');
click('Zoom / reset');drag(100,10);assert(read('panX')>0);
click('Reset');assert.equal(read('panX'),0);
assert.deepEqual(cv.engine.project(100,100,100),before);
console.log('PASS: orbit, projection, picking, pan and reset');
read("last.office.latest={meeting_id:'fixture',tasks:[]};last.source='SYNTHETIC_DEMO';render()");
let advance;root.setTimeout=fn=>{advance=fn;return 1};
click('Simulate activity');
assert.equal(read("activityMap.get('news')"),'RUNNING');
advance();assert.equal(read("activityMap.get('news')"),'COMPLETED');
assert.equal(read("routeProgress('news',performance.now()+3100)"),1);
assert.equal(read("routeProgress('news',performance.now()+8100)"),0);
advance();advance();assert.equal(read("activityMap.get('cro')"),'FAILED');
advance();advance();assert.equal(read("activityMap.get('ceo')"),'INTERRUPTED');
read("last.advisory.status='SOURCE_MISMATCH';render()");
assert.equal(read("activityMap.get('news')"),'OFFLINE');
assert.equal(read('dispatch.size'),0);
read("last.source='MOOMOO_READ_ONLY';last.office.latest.meeting_id='new';render()");
assert.equal(read('dispatch.size'),0);
assert.equal(read('replayAt'),-1);
console.log('PASS: local activity, illustrative delivery, failed, interrupted, mismatched ledger');
