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
