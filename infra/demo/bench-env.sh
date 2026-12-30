# Read by call.sh and `make bench-setup`: what the app, the broker and the board of the bench have to agree on. The broker is open to
# the whole Wi-Fi, so its password is a random one, made once and kept in data_cache (which git ignores). A line in .env wins.
while IFS='=' read -r key value; do
  value=${value%$'\r'}; value=${value#[\"\']}; value=${value%[\"\']}
  [ -n "$value" ] && export "$key=$value"
done < <(grep -E '^(MQTT_USER|MQTT_PASSWORD|EDGE_SECRET)=' .env 2>/dev/null || true)
if [ -z "${MQTT_PASSWORD:-}" ]; then
  mkdir -p data_cache
  [ -s data_cache/bench.password ] || (umask 077; openssl rand -hex 16 > data_cache/bench.password)
  MQTT_PASSWORD=$(cat data_cache/bench.password)
  export MQTT_PASSWORD
fi
export MQTT_HOST=127.0.0.1 MQTT_PORT=${MQTT_PORT:-1883} BENCH=true
