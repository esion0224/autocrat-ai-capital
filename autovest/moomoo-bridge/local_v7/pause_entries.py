"""Local operator command: pause future simulated entries. Never resumes or trades."""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

def pause(home):
    root=Path(home)
    root.mkdir(parents=True,exist_ok=True)
    target=root/'committee.json'
    raw=target.read_bytes() if target.exists() else None
    cfg=json.loads(raw.decode('utf-8-sig')) if raw is not None else {}
    if not isinstance(cfg,dict):raise ValueError('Invalid committee config; stop AUTOVEST manually.')
    cfg['pause_new_entries']=True
    if raw is not None:
        stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
        with (root/('committee.json.backup-'+stamp)).open('xb') as f:f.write(raw)
    fd,temp=tempfile.mkstemp(dir=root,prefix='committee.pause.',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(cfg,f,indent=2,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
        if (target.read_bytes() if target.exists() else None)!=raw:
            raise RuntimeError('Config changed concurrently. Stop AUTOVEST and retry.')
        os.replace(temp,target)
    finally:
        if os.path.exists(temp):os.unlink(temp)

if __name__=='__main__':
    pause(Path.home()/'.autovest-v7')
    print('New paper entries paused on future checks. Existing risk exits remain enabled.')
    print('An in-progress cycle may finish; stop AUTOVEST for an immediate service shutdown.')
