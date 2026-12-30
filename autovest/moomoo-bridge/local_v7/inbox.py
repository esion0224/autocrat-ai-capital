"""Local-only attention inbox. Receipts never mutate ledger, decisions or audit.
Only derived historical review/recovery messages can be marked read.
Live draft expiry and worker warnings are intentionally not dismissible.
"""
import json
import re
from datetime import datetime, timezone

WINDOW=48*3600
LIMIT=30
KINDS=('CHAIRMAN_DECISION','RECOVERY')
ID_RE=re.compile(r'^[a-f0-9]{64}$')

class InboxError(ValueError):pass


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS notification_receipts(
        event_hash TEXT PRIMARY KEY, read_at REAL NOT NULL)''')


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def row_event(kind,started,payload,ident,read_at,now):
    p=json.loads(payload)
    if kind=='CHAIRMAN_DECISION':
        stamp=p['decided'];decision=p['decision']
        if decision not in ('APPROVE','REJECT'):raise InboxError('INVALID_DECISION_RECORD')
        info={'decision':decision}
    elif kind=='RECOVERY':
        stamp=started
        if type(stamp) not in (int,float):raise InboxError('MISSING_CYCLE')
        missed=p['missed_slots']
        if type(missed) is not int or missed<1:raise InboxError('INVALID_RECOVERY_RECORD')
        info={'missed_slots':missed}
    else:return None
    if not now-WINDOW<=stamp<=now:return None
    return {'id':ident,'kind':kind,'utc':utc(stamp),'read':read_at is not None,
            'details':info}


def project(db,now):
    # Filter by indexed journal UTC date, then exact time. Bound displayed history.
    oldest=utc(now-WINDOW)[:10]
    rows=[]
    for kind,slot,payload,h,read_at in db.execute(
        '''SELECT j.kind,s.started,j.payload,j.row_hash,r.read_at
           FROM audit_journal j LEFT JOIN notification_receipts r ON r.event_hash=j.row_hash
           LEFT JOIN runtime_slots s ON s.slot=j.slot
           WHERE j.utc_day>=? AND j.kind IN ('CHAIRMAN_DECISION','RECOVERY')
           ORDER BY j.id DESC''',(oldest,)):
        event=row_event(kind,slot,payload,h,read_at,now)
        if event:rows.append(event)
        if len(rows)>=LIMIT:break
    return {'scope':'LOCAL_HISTORY_RECEIPTS_ONLY','items':rows,
            'unread':sum(not r['read'] for r in rows),'as_of_utc':utc(int(now//60)*60),
            'window_hours':48,'limit':LIMIT}


def mark_read(db,ident,now,mode):
    if mode!='LOCAL_PAPER':raise InboxError('LOCAL_MODE_REQUIRED')
    if not isinstance(ident,str) or not ID_RE.fullmatch(ident):raise InboxError('INVALID_EVENT_ID')
    item=next((r for r in project(db,now)['items'] if r['id']==ident),None)
    if item is None:raise InboxError('EVENT_NOT_AVAILABLE')
    db.execute('INSERT OR IGNORE INTO notification_receipts VALUES(?,?)',(ident,now))
    return {'id':ident,'read':True,'scope':'HISTORY_RECEIPT_ONLY'}
