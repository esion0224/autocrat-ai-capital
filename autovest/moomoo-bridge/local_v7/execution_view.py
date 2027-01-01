"""Read-only projection of committed paper fills and rule gates. Never places orders."""
import json

def project(db, state):
    audit=state.get('committee') or {}
    cfg=audit.get('execution_config') or {}
    roles=audit.get('roles') or []
    counts=dict(db.execute("SELECT kind,count(*) FROM audit_journal WHERE kind IN ('BUY','SELL') GROUP BY kind"))
    fills=[]
    for ident,kind,payload in db.execute("SELECT id,kind,payload FROM audit_journal WHERE kind IN ('BUY','SELL') ORDER BY id DESC LIMIT 30"):
        item=json.loads(payload)
        e=item.get('event',{})
        def dollars(key):
            v=e.get(key)
            return v/100 if type(v) is int else None
        fills.append(dict(id=ident,side=kind,utc=e.get('utc'),code=e.get('code'),
                          qty=e.get('qty'),reason=e.get('reason'),origin=item.get('origin'),
                          amount_usd=dollars('cost_cents' if kind=='BUY' else 'proceeds_cents'),
                          fee_usd=dollars('fee_cents'),realized_usd=dollars('realized_cents')))
    cycle_utc=_cycle_utc(state.get('last_cycle'))
    return dict(as_of=state.get('last_cycle'),gate=audit.get('runtime_gate'),
                calendar=(audit.get('session') or {}).get('status'),
                scheduled=(audit.get('session') or {}).get('scheduled'),
                paused=cfg.get('pause_new_entries'),auto_enabled=cfg.get('auto_enabled'),chairman_only=cfg.get('chairman_only'),
                authorized_contracts=cfg.get('authorized_contracts'),
                candidate=audit.get('code'),review_mode=audit.get('mode'),
                eligible_count=len(state.get('eligible',[])),halt=state.get('halt') is True,
                holds=[{'role':r.get('role'),'reason':r.get('reason')} for r in roles if r.get('vote')!='APPROVE'],
                last_cycle_blocks=[e.get('message') for e in state.get('events',[]) if
                   e.get('utc')==cycle_utc and str(e.get('message','')).startswith('BLOCK ')][-10:],
                buys=counts.get('BUY',0),sells=counts.get('SELL',0),fills=fills)

def _cycle_utc(t):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t,timezone.utc).isoformat() if t is not None else None
