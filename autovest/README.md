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
