# SinchaiSlot web

Next.js (App Router) app: the story page, the screens of the running village and the operator's app.

```bash
pnpm install
pnpm dev            # http://localhost:3000 (expects the API on :8000; /api is proxied)
pnpm build && pnpm start
pnpm test:e2e       # Playwright + axe; needs the API and the web app running (BASE_URL)
```

Screens: `/` story · `/judge` 90-second tour · `/twin` village · `/planner` plan of the day · `/phone` phone line ·
`/drive` drive and cabinet · `/ledger` receipts · `/lab` proof · `/cluster` three pumps · `/rollout` costs · `/trace` how a call was understood ·
`/hisaab` questions to the accounts · `/passport/P2` one pump · `/mitra` operator's app (works offline) · `/join` a visitor's own phone ·
`/board` board for the pump house, to print.
