# SinchaiSlot Phase 2 Demo Video Storyboard (3–5 minutes)

Run `docker compose up` (or `make api` + `make web`), verify `/twin` counters at `13:45`, then capture web clips with:
```bash
cd apps/web && node scripts/capture-film.mjs scripts/capture-shots.json
```

| Clip | Target duration | Screen / Asset | What the viewer sees & hears |
|---|---|---|---|
| S1 · Problem & Hero | 0:30 | `/` | Scroll through 06:00 dawn problem (CEEW 27%, 79% Bihar diesel, ₹3.00/m³ vs ₹4.00/m³). |
| S2 · Missed Call & UPI | 0:45 | `/phone` | Missed call -> Maithili callback -> press `1` -> Show UPI QR (test mode) -> Simulate paid -> 9-digit unlock code. |
| S3 · 13:40 Cloud Re-plan | 0:50 | `/twin` | Click **Jump to 13:45**, show nowcast drop, re-planned slots, Saathi callbacks, and live receipt/diesel counters + Single-line toggle. |
| S4 · One Drive, Three Motors & Retrofit | 0:50 | `/drive#changeover` | Switch pump -> flour mill (per-motor ACC 12s, 150%/30s overload spec, DC-side battery charger), trigger `FCF1` or `hopper_loaded`, scroll to Retrofit BOM. |
| S5 · Proof Lab & Governance | 0:45 | `/lab` & `/judge` | Show 20 sim-year bands, honest `-1.0%` planner ablation (Gini 0.27 & 100% groundwater cap), ASR WER sweep, and PM-KUSUM / CGWB governance card. |
| S6 · Hardware Bench (Insert when ready) | 0:30 | Physical ESP32 + relay + pump | Real ESP32 unlocking a relay/motor from a live plan. *(On hold until bench is assembled.)* |
| S7 · Field Signal (Insert when ready) | 0:30 | FPO / JEEViKA / farmer clip | Real letter or 30-second farmer confirmation from Samastipur. |
