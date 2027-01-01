# AUTOVEST AI CAPITAL
Bilingual (中文 / English) simulated AI investment desk. Paper trading only. No broker integration.

## Add to your repo without overwriting
    git clone https://github.com/esion0224/autocrat-ai-capital.git
    cd autocrat-ai-capital && git checkout -b autovest
    rsync -rcn --existing --itemize-changes ../autovest/ ./   # review: files that clash
    rsync -r --ignore-existing ../autovest/ ./                # copy new files only
    npm install && npm run build
    git add -A && git status && git commit -m "Add AUTOVEST app" && git push -u origin autovest
Then open a pull request. Merge clashing files (package.json, README, .gitignore) by hand.

## Deploy
Import the repo in Vercel (preset: Next.js). Without any variables the app runs in simulated mode.
Optional: add variables from .env.example, run supabase/schema.sql in Supabase, redeploy.

## Limits
- Data lives in browser localStorage. Supabase has schema and a connection check, not sync.
- Risk rules run in the browser; move them server-side before any multi-user or real-money use.
- No user login or rate limiting. The access code only protects AI spend.
- Free tiers have quotas and terms; Vercel Hobby is for non-commercial use.


## Phase 2 preview (market research, history, budget)
Deploy this branch as Preview first. Do NOT merge until the database migration and end-to-end checks pass.
1. In Supabase SQL Editor execute `supabase/phase2.sql` (additive, no existing rows altered). This is required even for a meeting with no symbol; without the budget RPC requests fail closed before calling Claude.
2. Ensure Preview has its own appropriate server environment variables: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, APP_ACCESS_CODE, AI_API_KEY, AI_MODEL. Use a test database/key when possible; if sharing existing project, preview and production budgets are deliberately shared. Existing production env stays unchanged.
3. Optional: register at https://finnhub.io/register only if eligible for personal/non-professional use. Set FINNHUB_API_KEY (Secret) and FINNHUB_PERSONAL_USE=true (only after checking terms). Free plan advertised 60/min and personal use; application caps 30/min and 200/UTC day. Quotes may be delayed/stale; provider timestamps are displayed. No volume in quote endpoint. News headlines/link only, no external article text.
4. Set SEC_USER_AGENT to an operator identification + real contact email (e.g. AUTOVEST admin@example.com, replace example). SEC EDGAR Company Facts is public without paid key; annual US-GAAP 10-K metrics only, no quarterly or custom-tag fallback. Different metrics may be from different periods. Missing facts stay unavailable. Respect SEC fair access.
5. FINNHUB_AI_SHARE_ALLOWED defaults off. Only set true if your license permits sending provider data to Claude AND retaining derived reports. Without it, meetings use SEC data only; the market tab is independently usable. Keep deployment private and never redistribute provider content.
6. Optional budget variables: AI_DAILY_CALLS (default 5, capped 20); AI_DAILY_RESERVED_TOKENS (default 40000, capped 150000); AI_MAX_OUTPUT_TOKENS (default 1500, capped 2500). UTC-day DB counters reserve attempts atomically, conservatively using UTF-8 bytes plus output and overhead; failed attempts are not refunded. This is an application quota, not a guaranteed dollar cap. Keep Anthropic auto-recharge off. No background calls.
7. Test `npm install && npm run build && node --test tests/phase2.test.mjs`. Preview smoke test: wrong access code rejected; market search and INTC quotes show source/time or explicit unavailable; watchlist max 10; meeting without symbol works; meeting with symbol shows context and truncated flag; history persists; quota exceeded refuses API. Never set live brokerage credentials.
Existing paper portfolio and employee settings remain browser-local; new meeting records are server-stored. One Claude response simulates committee opinions, not independent agents. No live trading or automated execution. This preview has access-code guards for server APIs, not full website identity authentication. The quote/news page has no automatic refresh. A failed or truncated response may still incur charges.
