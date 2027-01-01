"""14-role, dependency-aware, durable local office workflow.
Role checks are deterministic; no claim of independent LLM reasoning."""
import hashlib,json
from datetime import datetime,timezone

# Topological order: checks run from evidence teams to independent control and CEO.
DEPS={
 'news':(), 'earnings':(), 'technical':(), 'macro':(), 'intelligence':(), 'options':(), 'cto':(),
 'quant':('technical','earnings','macro'), 'cio':('news','intelligence','quant','options'),
 'cro':('cio','quant','options'), 'cfo':('cio',), 'compliance':('cro','cfo','cto'),
 'trader':('cro','compliance'), 'ceo':('news','earnings','technical','macro','intelligence','options','quant','cio','cro','cfo','cto','compliance','trader')
}
DEPTS={r:'RESEARCH' for r in ('news','earnings','technical','macro','intelligence','cio')}
DEPTS.update(options='TRADING',trader='TRADING',cro='CONTROL',cfo='CONTROL',cto='TECH_DATA',quant='TECH_DATA',compliance='CONTROL',ceo='EXECUTIVE')
LABELS={
 'news':'News analyst','earnings':'Earnings analyst','technical':'Technical analyst',
 'macro':'Macro analyst','intelligence':'Intelligence analyst','options':'Options analyst',
 'quant':'Quant analyst','cio':'Chief investment officer','cro':'Chief risk officer',
 'cfo':'Chief financial officer','cto':'Chief technology officer','compliance':'Compliance officer',
 'trader':'Paper trader','ceo':'Chief executive officer'
}
def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(x):
    return hashlib.sha256(canonical(x).encode('utf-8')).hexdigest()

def route(checks):
    """Preserve individual check, propagate upstream holds, attach handoffs."""
    if set(checks)!=set(DEPS):
        raise ValueError('Missing or unexpected role check')
    completed={}
    for role,deps in DEPS.items():
        item=checks[role]
        vote=item.get('vote')
        if vote not in ('APPROVE','HOLD'):
            raise ValueError('Unexpected role decision')
        upstream=[{'role':r,'vote':completed[r]['vote']} for r in deps]
        blocked=[r['role'] for r in upstream if r['vote']!='APPROVE']
        completed[role]={'role':role,'department':DEPTS[role],
            'vote':'APPROVE' if vote=='APPROVE' and not blocked else 'HOLD',
            'local_vote':vote,'reason':str(item.get('reason',''))[:500],
            'dependencies':list(deps),'handoffs':upstream,'upstream_holds':blocked,
            'task_status':'CHECKED' if vote=='APPROVE' and not blocked else 'BLOCKED',
            'engine':'LOCAL_RULES'}
    return completed

def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS office_meetings(
        slot INTEGER PRIMARY KEY, meeting_id TEXT NOT NULL UNIQUE,
        started_utc TEXT NOT NULL, gate TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS office_tasks(
        slot INTEGER NOT NULL, role TEXT NOT NULL, vote TEXT NOT NULL, task_status TEXT NOT NULL,
        payload TEXT NOT NULL, PRIMARY KEY(slot,role),
        FOREIGN KEY(slot) REFERENCES office_meetings(slot))''')
    db.execute('CREATE INDEX IF NOT EXISTS office_role_memory ON office_tasks(role,slot DESC)')
    db.execute('''CREATE TABLE IF NOT EXISTS office_stats(
        role TEXT PRIMARY KEY, completed INTEGER NOT NULL, blocked INTEGER NOT NULL,
        handoffs INTEGER NOT NULL)''')

def record(db,slot,now,audit,gate,events):
    """Create a scheduled review at most once per 15-minute window, or on a gate/fill change.
    Entire meeting is committed with the ledger and audit record by runtime.run_tick.
    """
    previous=db.execute('SELECT slot,gate FROM office_meetings ORDER BY slot DESC LIMIT 1').fetchone()
    actual_trades=[e for e in events if e.get('kind') in ('BUY','SELL')]
    if previous and slot//15==previous[0]//15 and gate==previous[1] and not actual_trades:
        return None
    role_results={r['role']:r for r in audit.get('roles',[])}
    ordered=route({r:{'vote':role_results[r].get('local_vote',role_results[r]['vote']),
                       'reason':role_results[r]['reason']} for r in DEPS})
    meeting_id='office_'+str(slot)
    when=datetime.fromtimestamp(now,timezone.utc).isoformat()
    payload={'meeting_id':meeting_id,'slot':slot,'started_utc':when,
        'gate':gate,'decision':audit['mode'],'code':audit.get('code'),
        'committee_meeting_id':audit.get('meeting_id'),'evidence_hash':audit.get('evidence_hash'),
        'execution_events':[{'kind':e['kind'],'reason':e.get('reason'),'code':e.get('code')} for e in actual_trades],
        'engine':'LOCAL_RULES','tasks':[]}
    for i,(role,result) in enumerate(ordered.items(),1):
        task={**result,'task_id':meeting_id+'_'+role,'sequence':i}
        payload['tasks'].append(task)
    h=digest(payload)
    db.execute('INSERT INTO office_meetings VALUES(?,?,?,?,?,?)',(slot,meeting_id,when,gate,canonical(payload),h))
    for task in payload['tasks']:
        role=task['role'];blocked=int(task['vote']=='HOLD')
        db.execute('INSERT INTO office_tasks VALUES(?,?,?,?,?)',(slot,role,task['vote'],task['task_status'],canonical(task)))
        db.execute('''INSERT INTO office_stats VALUES(?,?,?,?)
            ON CONFLICT(role) DO UPDATE SET completed=completed+1,
            blocked=blocked+excluded.blocked,handoffs=handoffs+excluded.handoffs''',
            (role,1,blocked,len(task['handoffs'])))
    return {'meeting_id':meeting_id,'slot':slot,'digest':h,'task_count':len(ordered)}

def summary(db):
    row=db.execute('SELECT payload,digest FROM office_meetings ORDER BY slot DESC LIMIT 1').fetchone()
    stats={r:{'reviews':n,'holds':b,'handoffs':h} for r,n,b,h in db.execute('SELECT * FROM office_stats')}
    roster=[]
    for role in DEPS:
        memory=[]
        for (p,) in db.execute('SELECT payload FROM office_tasks WHERE role=? ORDER BY slot DESC LIMIT 3',(role,)):
            item=json.loads(p)
            memory.append({'task_id':item['task_id'],'vote':item['vote'],'reason':item['reason']})
        roster.append({'role':role,'department':DEPTS[role],'title':LABELS[role],
                       **stats.get(role,{'reviews':0,'holds':0,'handoffs':0}),'memory':memory})
    return {'engine':'LOCAL_RULES','role_count':len(DEPS),'latest':json.loads(row[0]) if row else None,
            'latest_digest':row[1] if row else None,'roster':roster}

def verify(db):
    """Check task payloads/stats against each hash-chained OFFICE journal record.
    Old V7.2 databases have no office entries; accepted until migrated on startup."""
    exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='office_meetings'").fetchone()
    links={}
    for slot,payload in db.execute("SELECT slot,payload FROM audit_journal WHERE kind='OFFICE'"):
        if slot in links: raise ValueError('Duplicate office journal slot')
        links[slot]=json.loads(payload)
    if not exists:
        if links: raise ValueError('Missing office tables')
        return
    expected={}
    seen=set()
    for slot,mid,when,gate,encoded,h in db.execute('SELECT * FROM office_meetings ORDER BY slot'):
        obj=json.loads(encoded); link=links.get(slot)
        if (not link or link.get('digest')!=h or h!=digest(obj) or obj['slot']!=slot or
                obj['meeting_id']!=mid or obj['started_utc']!=when or obj['gate']!=gate or
                link.get('meeting_id')!=mid or link.get('task_count')!=len(DEPS)):
            raise ValueError('Office meeting integrity failure')
        tasks={t['role']:t for t in obj['tasks']}
        if len(obj['tasks'])!=len(DEPS) or set(tasks)!=set(DEPS): raise ValueError('Office role mismatch')
        persisted={r:(v,s,json.loads(p)) for r,v,s,p in db.execute(
            'SELECT role,vote,task_status,payload FROM office_tasks WHERE slot=?',(slot,))}
        if set(persisted)!=set(tasks): raise ValueError('Missing office task')
        for role,task in tasks.items():
            if persisted[role]!=(task['vote'],task['task_status'],task): raise ValueError('Office task integrity failure')
            counts=expected.setdefault(role,[0,0,0])
            counts[0]+=1;counts[1]+=int(task['vote']=='HOLD');counts[2]+=len(task['handoffs'])
        seen.add(slot)
    if set(links)!=seen: raise ValueError('Missing office meeting')
    if db.execute('SELECT count(*) FROM office_tasks').fetchone()[0]!=len(seen)*len(DEPS):
        raise ValueError('Unexpected office task rows')
    actual={r:[n,b,h] for r,n,b,h in db.execute('SELECT * FROM office_stats')}
    if expected!=actual: raise ValueError('Office statistic integrity failure')
