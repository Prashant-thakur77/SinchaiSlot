#!/bin/bash
# Everything the spoken call needs, in one window: the API, the web app and https for phones. Ctrl-C stops all of it.
# BENCH=1 is for our own firmware on the real small pump (docs/bench.md): the message broker for its boards; BENCH=sim plays them too. Harsh's boards: table.py.
set -euo pipefail
cd "$(dirname "$0")/../.."
API_PORT=${API_PORT:-8000} WEB_PORT=${WEB_PORT:-3000}
case "${BENCH:-}" in "") target=call ;; sim) target=bench-sim ;; *) target=bench ;; esac
unset BENCH
for port in "$API_PORT" "$WEB_PORT"; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is in use. Choose others: make $target API_PORT=8100 WEB_PORT=3100"; exit 1
  fi
done
case "$target" in bench|bench-sim) broker=1 ;; *) broker= ;; esac
if [ -n "$broker" ]; then
  . infra/demo/bench-env.sh
  if [ "$target" = bench ]; then MQTT_PORT=1883; fi  # where the boards look for it
  if lsof -nP -iTCP:"$MQTT_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $MQTT_PORT is in use, probably by another message broker (docker compose has one). Stop that one first."; exit 1
  fi
fi
grep -qE '^SARVAM_API_KEY=.+' .env 2>/dev/null || echo "No SARVAM_API_KEY in .env: the calls will be in writing only."
[ -d apps/web/node_modules ] || (cd apps/web && npx --yes pnpm@12.14.0 install --frozen-lockfile)
export API_INTERNAL_URL="http://localhost:$API_PORT"
echo "Building the web app, about a minute the first time…"
(cd apps/web && npx next build >/dev/null)
pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT
env -u VIRTUAL_ENV uv run uvicorn sinchai_api.main:app --port "$API_PORT" --log-level warning & pids+=($!)
if [ -n "$broker" ]; then env -u VIRTUAL_ENV uv run python -m sinchai_edge.broker --port "$MQTT_PORT" & pids+=($!); fi
(cd apps/web && exec node node_modules/next/dist/bin/next start -p "$WEB_PORT" >/dev/null) & pids+=($!)
until curl -sf "http://localhost:$API_PORT/health" >/dev/null && curl -sf -o /dev/null "http://localhost:$WEB_PORT/join"; do
  kill -0 "${pids[0]}" 2>/dev/null || { echo "The API stopped."; exit 1; }
  sleep 1
done
echo; echo "On this computer:  http://localhost:$WEB_PORT/phone"
if [ "$target" != call ]; then echo "The real pump:     http://localhost:$WEB_PORT/bench"; fi
if [ "$target" = bench-sim ]; then env -u VIRTUAL_ENV uv run python -m sinchai_edge.bench_twin <&0 & pids+=($!); fi
WEB_PORT="$WEB_PORT" node apps/web/scripts/phone-https.mjs & pids+=($!)
wait
