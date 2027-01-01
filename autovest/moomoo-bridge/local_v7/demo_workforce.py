"""Create a standalone synthetic preview of the office from actual workflow data.
No OpenD, account queries, external LLMs, or permanent ledger.
"""
import json,tempfile
from pathlib import Path
from test_local import T,A,spec,snap
from test_committee import config
import runtime, model_router

def build(output=None):
    output=Path(output or Path(__file__).parent)
    with tempfile.TemporaryDirectory(prefix='autovest-v78-demo-') as tmp:
        path=Path(tmp)/'demo.sqlite'
        run=lambda t,c,d:runtime.run_tick(path,dict(d,synthetic_demo=True),spec,c,mode='SYNTHETIC_DEMO',now=t)
        first=run(T,config(T),snap(T,b=None))
        run(T+60,config(T+60),snap(T+60,a=8,b=None))
        cfg=config(T+900);del cfg['evidence'][A]['news']
        last=run(T+900,cfg,snap(T+900,b=None))
        result={'warning':'SYNTHETIC ONLY: no live market data or real model calls.',
                'first_meeting':first['office']['latest'],'latest':last['office']['latest'],
                'audit':runtime.inspect(path),'report':last['report']}
        (output/'DEMO_V78_RESULT.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        state={**last,'source':'SYNTHETIC_DEMO','status':'synthetic demo','updated':T+900,'quotes':[],
            'accounts':{},'analysis':{'provider':'SYNTHETIC DEMO / NO MODEL','cloud_calls':0,'risk':'DEMO'},
            'advisory':model_router.queue_view(Path(tmp)/'demo-advisory.sqlite',last['office']['latest'],path,{},T+900)}
        state['scheduler']['startup_audit_verified']=True
        review_cfg={**config(T),'chairman_review_only':True,'local_paper_auto':False}
        review=runtime.run_tick(Path(tmp)/'approval_demo.sqlite',dict(snap(T,b=None),synthetic_demo=True),
                               spec,review_cfg,mode='SYNTHETIC_DEMO',now=T)
        assert not review['paper']['positions']
        state['approvals']=review['approvals']

        data=json.dumps(state,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
        html=Path(__file__).with_name('dashboard_v7.html').read_text(encoding='utf-8')
        html=html.replace('<p id="status"></p>','<p style="color:#ffd98c;border:1px solid #967c46;padding:10px;border-radius:8px">SYNTHETIC DEMO / 合成演示 · 非真实行情，未连接AI模型</p><p id="status"></p>')
        html=html.replace('refresh();setInterval(refresh,2000);','last='+data+';render();')
        if 'setInterval(refresh,2000)' in html:raise RuntimeError('Preview not detached')
        cover=Path(__file__).with_name('cover.jpg')
        if cover.exists():
            import base64
            img=base64.b64encode(cover.read_bytes()).decode('ascii')
            html=html.replace('<main id="main">',f'<div id="poster"><img alt="AUTOVEST 3D" src="data:image/jpeg;base64,{img}"><p>静态预览 · 请在支持 JavaScript 的浏览器中打开以旋转和回放。</p></div><main id="main">')
        (output/'office_preview_v78.html').write_text(html,encoding='utf-8')
        return state
if __name__=='__main__':build()
