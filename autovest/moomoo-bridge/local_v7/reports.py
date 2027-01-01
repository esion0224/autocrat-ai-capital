"""Local audit summary; no network access."""
from datetime import datetime, timezone

def report(ledger, now):
    events=ledger.get('events',[])
    day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    today=[e for e in events if e.get('utc','').startswith(day)]
    return {'utc_day':day,'equity_usd':ledger.get('equity'),'cash_usd':ledger.get('cash'), 'buys':sum(e['message'].startswith('PAPER BUY') for e in today),'sells':sum(e['message'].startswith('PAPER SELL') for e in today),'blocks':sum(e['message'].startswith('BLOCK') for e in today),'halt':ledger.get('halt',False),'scope':'retained local events only; equity may be stale'}
