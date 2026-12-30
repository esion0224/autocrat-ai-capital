# V7.17 mobile office (synthetic-only preview)

Open `/mobile-office.html` on the Vercel **preview** deployment. The embedded office image and role counts render without JavaScript. On a compatible browser, tap the gold button to start an interactive software-rendered 3D scene; rotate, zoom, select roles, replay a synthetic meeting or simulate role activity. The return button stops all preview timers. No API keys, credentials, live quotes, account balances, network requests, or orders are included. No permission to publish real account or market data is implied. This is a historical test fixture, not a running investment engine. The existing local Windows/OpenD system is unchanged.

## Reproduce and test
From `autovest/moomoo-bridge/local_v7`:

```
python build_mobile.py --output ../../public/mobile-office.html
node test_mobile.cjs ../../public/mobile-office.html
python -m unittest discover -q
```

`mobile_cover.b64` embeds the existing original office render. The generator uses an isolated temporary synthetic ledger and refuses non-synthetic sources. The static HTML blocks network requests with CSP. Test uses a Node canvas mock, not a physical iPhone. Verify Safari and Android Chrome and the preview deployment before promoting. No production deployment is authorized by this change.

Open `/mobile-office.html#approval-center` to jump to the synthetic Chairman review draft. No approval may be submitted from this static page.

Open `/mobile-office.html#daily-operations` for the historical synthetic Singapore-date daily operations report.

Open `/mobile-office.html#attention-center` for the synthetic chairman inbox. The preview cannot mark records read, approve a trade, or send push notifications.

The main web Dashboard supports manual import of a minimal user-exported local status file. The offline synthetic office page does not expose export or import actions. No automatic upload, server storage, push or trade permission.

V7.16: the synthetic preview includes the 14-role advisory queue in disabled mode. No model server is started by the demo. Local queue/budget and cooldown information is not uploaded.

V7.17: the unified launcher and read-only account sync are local Windows features. The phone page explicitly states it is a synthetic preview and does not start the local service or query real accounts.
