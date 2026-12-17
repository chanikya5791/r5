#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
: "${SHOPLITE_JDBC_URL:?Set a JDBC URL for an isolated PostgreSQL database}"
: "${SHOPLITE_DB_USER:?Set the PostgreSQL user}"
work=$(mktemp -d)
pids=()
finish() {
  local pid
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
  printf 'Logs and fixture stores: %s\n' "$work"
}
trap finish EXIT
(cd "$root/r2/polyglot" && mvn -q -DskipTests package)
(cd "$root/r3/polyglot" && go build -o "$work/catalog" .)
rustc --edition 2021 "$root/r4/polyglot/worker.rs" -o "$work/worker"
python3 -m venv "$work/python"
"$work/python/bin/python" -m pip install -r "$root/r6/polyglot/requirements.txt"
STOCK_DB="$work/stock.json" "$work/catalog" >"$work/catalog.log" 2>&1 & pids+=("$!")
PROFILES_DB="$work/profiles.sqlite" "$work/python/bin/python" "$root/r6/polyglot/server.py" >"$work/profiles.log" 2>&1 & pids+=("$!")
java -jar "$root/r2/polyglot/target/orders-1.0.0.jar" --server.address=127.0.0.1 --server.port=18102 \
  --shoplite.catalog=http://127.0.0.1:18103 --shoplite.profiles=http://127.0.0.1:18106 \
  --spring.datasource.url="$SHOPLITE_JDBC_URL" --spring.datasource.username="$SHOPLITE_DB_USER" >"$work/orders.log" 2>&1 & pids+=("$!")
node "$root/r1/polyglot/server.mjs" >"$work/ui.log" 2>&1 & pids+=("$!")
for port in 18102 18103 18106; do curl -fsS --retry 15 --retry-connrefused --retry-delay 1 "http://127.0.0.1:$port/health" >/dev/null; done
"$work/worker" >"$work/worker.log" 2>&1 & pids+=("$!")
ruby "$root/r7/polyglot/fulfillment_test.rb"
(cd "$root/r5/e2e" && ./node_modules/.bin/playwright test --project=chromium tests/polyglot.spec.ts)
