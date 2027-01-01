"""Read-only local dashboard. No cloud transport or order methods."""
import time
from datetime import datetime, timezone

SYMBOLS = ['US.INTC','US.NVDA','US.AMD','US.TSLA','US.PLTR']
INTERVAL = 60

def show(result, fields):
    status, frame = result
    if status != 0:
        print('Query unavailable; no fresh data.')
        return False
    cols = [c for c in fields if c in frame.columns]
    print(frame[cols].to_string(index=False) if cols else 'No supported fields')
    return True

def poll(quote, trade, environments):
    print('\nUTC retrieval:', datetime.now(timezone.utc).isoformat())
    print('Moomoo snapshot; exchange timestamp may be stale or delayed.')
    ok = show(quote.get_market_snapshot(SYMBOLS), ['code','update_time','last_price','volume'])
    status, accounts = trade.get_acc_list()
    if status != 0:
        print('Account list unavailable.')
        return False
    for label, env in environments:
        print('\n' + label)
        rows = accounts[accounts['trd_env'] == env]
        if 'acc_status' in rows.columns:
            rows = rows[rows['acc_status'] == 'ACTIVE']
        if len(rows) != 1:
            print('No unique active account; skipped.')
            continue
        account = int(rows.iloc[0]['acc_id'])
        ok = show(trade.accinfo_query(trd_env=env, acc_id=account), ['currency','total_assets','cash','power','market_val','usd_cash']) and ok
        ok = show(trade.position_list_query(trd_env=env, acc_id=account), ['code','qty','cost_price','nominal_price','market_val','pl_val','pl_ratio','currency']) and ok
    return ok

def main():
    from moomoo import OpenQuoteContext, OpenSecTradeContext, TrdMarket, SecurityFirm, TrdEnv
    print('AUTOVEST Bridge V2 | LOCAL ONLY | READ ONLY | Ctrl+C to stop')
    while True:
        quote = trade = None
        try:
            quote = OpenQuoteContext(host='127.0.0.1', port=11111)
            trade = OpenSecTradeContext(filter_trdmarket=TrdMarket.US, host='127.0.0.1', port=11111, security_firm=SecurityFirm.FUTUSG)
            while poll(quote, trade, [('REAL',TrdEnv.REAL),('SIMULATE',TrdEnv.SIMULATE)]):
                time.sleep(INTERVAL)
        except KeyboardInterrupt:
            return
        except Exception as exc:
            print('Connection/query failure:', type(exc).__name__)
        finally:
            for ctx in (trade, quote):
                if ctx is not None:
                    try:
                        ctx.close()
                    except Exception:
                        pass
        print('Reconnecting in 60 seconds; previous values are not current.')
        time.sleep(INTERVAL)

if __name__ == '__main__':
    main()
