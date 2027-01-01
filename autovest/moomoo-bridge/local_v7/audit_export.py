"""Read-only verification/export of the private local paper audit journal."""
import argparse
import json
from contextlib import closing
from pathlib import Path
import runtime

def export(path,destination):
    dest=Path(destination)
    created=False
    try:
        with closing(runtime.open_readonly(path)) as db:
            with db:
                db.execute('BEGIN')
                verified=runtime.verify(db)
                with dest.open('x',encoding='utf-8') as f:
                    created=True
                    f.write(runtime.canonical({'kind':'EXPORT_HEADER','mode':runtime.get_meta(db,'mode'),
                         'coverage_start':runtime.get_meta(db,'coverage_start'),**verified})+'\n')
                    for row in db.execute('SELECT id,utc_day,kind,slot,payload,prev_hash,row_hash FROM audit_journal ORDER BY id'):
                        ident,day,kind,slot,payload,prev,h=row
                        f.write(runtime.canonical(dict(id=ident,utc_day=day,kind=kind,slot=slot,
                            payload=json.loads(payload),prev_hash=prev,row_hash=h))+'\n')
        return verified
    except BaseException:
        if created:
            dest.unlink(missing_ok=True)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('--export',type=Path,help='Create a NEW JSONL file; existing files are not overwritten')
    args=p.parse_args()
    print(json.dumps(export(args.database,args.export) if args.export else runtime.inspect(args.database),indent=2))
if __name__=='__main__':main()
