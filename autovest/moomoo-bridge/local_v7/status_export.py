"""Local user-initiated, minimal read-only operations status file.

No network, prices, balances, positions, symbols, notes, API keys, staff names,
trade execution or automatic upload. Explicitly not authenticated by a server.
"""
import json
import math
from datetime import datetime
from pathlib import Path
import workforce

SCHEMA='AUTOVEST_OPERATION_STATUS_V1'
REGISTRY=json.loads(Path(__file__).with_name('role_registry.json').read_text(encoding='utf-8'))
ROLES=tuple(r['id'] for r in REGISTRY['roles'])
if len(ROLES)!=14 or set(ROLES)!=set(workforce.DEPS) or any(
        r['department']!=workforce.DEPTS[r['id']] for r in REGISTRY['roles']):
    raise RuntimeError('Local role registry mismatch')
MODEL_STATES={'IDLE','RUNNING','COMPLETED','FAILED','INTERRUPTED','UNAVAILABLE'}

def ms(value):
    try:
        d=datetime.fromisoformat(value)
        if d.tzinfo is None:return None
        return int(d.timestamp()*1000)
    except (TypeError,ValueError,OverflowError):return None

def project(state,now):
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:raise ValueError('INVALID_CLOCK')
    sch=state.get('scheduler') or {}
    if sch.get('mode')!='LOCAL_PAPER' or state.get('source')=='SYNTHETIC_DEMO':
        raise ValueError('LOCAL_MODE_REQUIRED')
    stamp=int(now*1000)
    last=ms(sch.get('last_run'))
    health=(state.get('service_health') or {}).get('paper') or {}
    # An observed worker must have a current persisted cycle and fresh heartbeat.
    age=health.get('age_seconds')
    available=(last is not None and 0<=stamp-last<=90000 and
        sch.get('status') not in ('AUDIT_HALT','RECOVERING','CLOCK_ROLLBACK') and
        health.get('state') in ('WAITING','CHECKING') and type(age) in (int,float) and
        math.isfinite(age) and 0<=age<=90)
    meet=(state.get('office') or {}).get('latest') or {}
    moment=ms(meet.get('started_utc'))
    tasks=meet.get('tasks') or []
    by_role={t.get('role'):t.get('vote') for t in tasks if isinstance(t,dict)}
    coherent=(available and moment is not None and moment<=last and len(tasks)==len(ROLES)
              and set(by_role)==set(ROLES) and all(v in ('APPROVE','HOLD') for v in by_role.values()))
    ad=state.get('advisory') or {}
    notes=ad.get('notes') or []
    activities={n.get('role'):n.get('activity') for n in notes if isinstance(n,dict)}
    model_ok=coherent and ad.get('status') in ('NOT_RUN','LOCAL_ADVISORY_ONLY')
    # NOT_RUN always means no local model task; don't accept attached activity.
    if ad.get('status')!='LOCAL_ADVISORY_ONLY':activities={}
    rows=[]
    for role in ROLES:
        activity=activities.get(role,'IDLE') if model_ok else 'UNAVAILABLE'
        rows.append({'id':role,'rule':by_role[role] if coherent else 'NO_RECORD',
                     'activity':activity if activity in MODEL_STATES else 'UNAVAILABLE'})
    ap=state.get('approvals') or {}
    pending=ap.get('pending_total')
    if not(available and ap.get('enabled') is True and not ap.get('error') and
           type(pending) is int and 0<=pending<=2):pending=None
    return {'schema':SCHEMA,'created_ms':stamp,'engine':'OBSERVED' if available else 'UNAVAILABLE',
            'meeting_ms':moment if coherent else None,'pending_reviews':pending,'roles':rows}
