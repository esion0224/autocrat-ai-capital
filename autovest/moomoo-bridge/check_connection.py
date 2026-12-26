"""Local-only OpenD diagnostic. No orders, credentials, or cloud uploads."""
import sys
from moomoo import OpenQuoteContext, RET_OK

def main():
    ctx = OpenQuoteContext(host='127.0.0.1', port=11111)
    try:
        ret, data = ctx.get_global_state()
        if ret != RET_OK:
            print('OpenD state unavailable:', data)
            return 1
        print('OpenD connection established; quote login:', data.get('qot_logined', 'unknown'))
        ret, data = ctx.get_market_snapshot(['US.INTC'])
        if ret != RET_OK:
            print('Quote unavailable (check permissions):', data)
            return 2
        cols = [c for c in ['code','update_time','last_price','volume'] if c in data.columns]
        print(data[cols].to_string(index=False))
        print('Source: Moomoo OpenD. Snapshot may be delayed or stale.')
        return 0
    finally:
        ctx.close()

if __name__ == '__main__':
    sys.exit(main())
