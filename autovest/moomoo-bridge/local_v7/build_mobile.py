"""Generate a self-contained phone preview using only synthetic data.
No broker connection, cloud API, authentication code or local account data.
"""
from pathlib import Path
import argparse
import base64
import json
import re
import tempfile
from demo_workforce import build

ROOT = Path(__file__).resolve().parent
CSS = """
<style>
:root{color-scheme:dark;font-family:system-ui,sans-serif}
*{box-sizing:border-box}
body{margin:0;background:#0b1526;color:#e9edf4}
.top{max-width:1000px;margin:auto;padding:20px 16px 8px;display:flex;align-items:center;justify-content:space-between;gap:12px}
h1{margin:0;font-size:clamp(18px,5vw,26px);line-height:1.25;color:#efd298;letter-spacing:.025em}
.kicker{font-size:12px;color:#d9e2ec;line-height:1.45;margin:5px 0}
.mobile{max-width:1000px;margin:auto;padding:0 16px 24px}
.hero{background:#f3e9da;border-radius:18px;overflow:hidden;margin:0}
.hero img{display:block;width:100%;height:auto;aspect-ratio:1680/1110;object-fit:contain}
.hero figcaption{font-size:13px;text-align:center;background:#efe3cf;color:#503d27;padding:12px}
.mobile-demo{font-size:12px;color:#ffe3ad;border-left:3px solid #c99e58;padding:8px 10px;background:#17263c;margin:10px 0}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:14px 0}
.stats div{background:#132238;border:1px solid #293c52;padding:12px;border-radius:12px}
.stats b{font-size:25px;color:#f3d29a;display:block}
.stats span{font-size:12px;color:#cbd6e3}
button{font:inherit;color:#eef1f5;cursor:pointer;border:1px solid #41546e;border-radius:10px;background:#16283f;min-height:44px;padding:9px 12px;touch-action:manipulation}
button:focus-visible{outline:2px solid #f4d58c;outline-offset:3px}
#enter{background:#e6c078;color:#17263c;border:none;border-radius:12px;font-weight:700;width:100%;font-size:16px;margin:2px 0 10px}
#enter:disabled{opacity:.55}
.fold{margin:12px 0;background:#132238;border:1px solid #293c52;border-radius:12px;padding:12px 14px}
summary{cursor:pointer;min-height:32px;font-size:14px;font-weight:650}
.fold p{font-size:13px;line-height:1.6}
section{padding:14px;margin:12px 0;background:#112139;border:1px solid #304258;overflow:hidden}
section h2{font-size:18px;color:#f3d29a;margin:2px 0 12px}
section p{font-size:13px;line-height:1.5}
.office-canvas{display:block;width:100%;height:auto;touch-action:none;background:#f3e9da}
.office-controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;padding:8px}
.office-legend{grid-column:1/-1}
.office{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.desk{min-width:0;width:100%;padding:9px;text-align:left}
.desk p{overflow-wrap:anywhere}
.metric-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
table{display:block;overflow:auto;width:100%;font-size:13px}
#main[hidden],#preview[hidden]{display:none}
#status{font-size:12px;color:#e6c078;overflow-wrap:anywhere}
@media(max-width:390px){.top{padding:12px}.mobile{padding:0 10px 20px}.stats div{padding:9px}.stats b{font-size:22px}.office-controls button{padding:8px;font-size:13px}}
</style>
"""

def mobile_html(state,poster):
    source=(ROOT/'dashboard_v7.html').read_text(encoding='utf-8')
    css=source[:source.index('</style>')+8]
    source=source[source.index('<script>')+8:source.index('</script>')]
    # The entire public artifact is generated from a temporary ledger, never a live snapshot.
    if state.get('source')!='SYNTHETIC_DEMO' or state.get('accounts') or state.get('quotes'):
        raise ValueError('Only isolated synthetic fixtures are allowed')
    data=json.dumps(state,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
    
    # Mobile display has explicit launch, smaller depth buffer and no automatic replay.
    source=source.replace('canvas.width=1200;canvas.height=850','canvas.width=800;canvas.height=567')
    source=source.replace("replayAt=!reduced&&typeof performance!=='undefined'&&demo?performance.now():-1;","replayAt=-1;")
    source=source.replace("本地只读 · 禁止交易及云端上传","历史合成样本 · 无账户连接").replace("Local read only · No orders or cloud upload","Historical synthetic sample · No account connection")
    # Phone preview does not contain a live fetch path.
    source=source[:source.index('let busy=false,dirty=true;')]+'''
last='''+data+''';
let entered=false;
const launch=document.getElementById('enter'), back=document.getElementById('back');
function openInteractive(){
 if(entered)return;
 try{
   document.getElementById('error').textContent='';
   render();
   entered=true;
   document.getElementById('preview').hidden=true;
   document.getElementById('main').hidden=false;
   back.hidden=false;
   document.getElementById('mode').textContent=tr('互动 3D · 合成演示', 'Interactive 3D · Synthetic demo');
 }catch(err){
   closeInteractive();
   document.getElementById('preview').hidden=false;
   document.getElementById('error').textContent=tr('当前预览器无法运行 3D。仍可查看办公室图片。','This viewer cannot run 3D. The office image is still available.');
 }
}
function closeInteractive(){
 entered=false;document.getElementById('preview').hidden=false;document.getElementById('main').hidden=true;
 document.getElementById('main').replaceChildren();back.hidden=true;
 if(typeof cancelAnimationFrame==='function')cancelAnimationFrame(animation);
 if(guideTimer!==null)clearTimeout(guideTimer);
 replayAt=-1;pausedAt=null;dispatch.clear();dragging=false;liveKey=null;activityMap.clear();
 document.getElementById('status').textContent='';
 document.getElementById('mode').textContent=tr('手机预览 · 合成演示','Mobile preview · Synthetic demo');
}
launch.disabled=false;launch.onclick=openInteractive;back.onclick=closeInteractive;
if(typeof location!=='undefined'&&['#approval-center','#daily-operations','#attention-center'].includes(location.hash)){
 openInteractive();document.getElementById(location.hash.slice(1))?.scrollIntoView?.({block:'start'});
}
document.getElementById('lang').onclick=()=>{
 zh=!zh; document.documentElement.lang=zh?'zh':'en';
 document.getElementById('lang').textContent=zh?'English':'中文';
 launch.textContent=tr('进入运营总览及 3D','Open operations and 3D');
 back.textContent=tr('返回办公室图片','Back to office image');
 document.getElementById('mobileNotice').textContent=tr('仅合成演示 · 没有真实行情、模型调用或账户连接。','Synthetic demo only · No live quotes, model calls or account connection.');
 document.getElementById('mode').textContent=entered?tr('互动 3D · 合成演示','Interactive 3D · Synthetic demo'):tr('手机预览 · 合成演示','Mobile preview · Synthetic demo');
 document.getElementById('caption').textContent=tr('CEO 独立办公室 · 四个部门 · 22 席会议室','CEO office · Four departments · 22-seat boardroom');
 for(const [id,a,b] of [['employees','AI 岗位','AI roles'],['vacancies','预留位','Reserved'],['boardroom','会议席','Meeting seats'],['departments','查看部门及岗位','Departments and seats'],['roster','CEO 1 · 投资研究 6+2 · 风控合规 3+2 · 交易 2+2 · 技术数据 2+2。','CEO 1 · Research 6+2 · Risk 3+2 · Trading 2+2 · Tech 2+2.'],['fallback','可直接查看图片。互动按钮无法启用时，请使用支持 JavaScript 的浏览器。','View the image directly. If interactive mode is unavailable, open in a JavaScript-enabled browser.']])document.getElementById(id).textContent=tr(a,b);
 if(entered)render();
};
'''
    img=base64.b64encode(poster).decode('ascii')
    return re.sub(r'<title>[^<]*</title>',"""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'"><title>AUTOVEST | Mobile Office</title>""",css,count=1)+CSS+f'''
<header class="top"><div><h1>AUTOVEST AI CAPITAL</h1><p class="kicker" id="mode">手机预览 · 合成演示</p></div><button id="lang">English</button></header>
<div class="mobile"><p class="mobile-demo" id="mobileNotice">仅合成演示 · 没有真实行情、模型调用或账户连接。</p>
<div id="preview">
<figure class="hero"><img src="data:image/webp;base64,{img}" alt="AUTOVEST 三维办公室，CEO 办公室、四个部门及会议室" width="1680" height="1110"><figcaption id="caption">CEO 独立办公室 · 四个部门 · 22 席会议室</figcaption></figure>
<div class="stats"><div><b>14</b><span id="employees">AI 岗位</span></div><div><b>8</b><span id="vacancies">预留位</span></div><div><b>22</b><span id="boardroom">会议席</span></div></div>
<button id="enter" disabled>进入运营总览及 3D</button><p id="error" role="status"></p>
<details class="fold"><summary id="departments">查看部门及岗位</summary><p id="roster">CEO 1 · 投资研究 6+2 · 风控合规 3+2 · 交易 2+2 · 技术数据 2+2。</p></details>
<p id="fallback" class="kicker">可直接查看图片。互动按钮无法启用时，请使用支持 JavaScript 的浏览器。</p>
</div>
<button id="back" hidden>返回办公室图片</button><div id="status" role="status"></div><main id="main" hidden></main></div>
<script>{source}</script></html>'''

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT/'mobile-office.html')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        state=build(Path(tmp))
    poster=base64.b64decode((ROOT/'mobile_cover.b64').read_text(encoding='ascii'),validate=True)
    html=mobile_html(state,poster)
    args.output.write_text(html,encoding='utf-8')

if __name__=='__main__':main()
