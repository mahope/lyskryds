#!/usr/bin/env bash
# Røgtest mod en kørende server: ./scripts/smoke.sh [base-url]
set -euo pipefail
BASE="${1:-http://127.0.0.1:8000}"

geo() {
  curl -sfG "$BASE/api/adresser" --data-urlencode "q=$1" --data-urlencode "limit=1" \
    | python3 -c 'import sys,json; r=json.load(sys.stdin)[0]; print(r["tekst"], "|", "%s,%s" % (r["lon"], r["lat"]))'
}

rute() {
  local a b
  a="$(geo "$1")"; b="$(geo "$2")"
  echo "Fra: ${a%% |*}"
  echo "Til: ${b%% |*}"
  curl -sfG "$BASE/api/rute" --data-urlencode "fra=${a##*| }" --data-urlencode "til=${b##*| }" \
    | python3 -c '
import sys, json
d = json.load(sys.stdin)
for k, navn in (("uden_lyskryds", "Færrest lyskryds"), ("normal", "Hurtigste")):
    r = d[k]
    print("  %s: %d lyskryds, %.1f min, %.1f km" % (navn, r["lyskryds"], r["tid_s"]/60, r["distance_m"]/1000))
'
}

curl -sf "$BASE/api/health"; echo
rute "${2:-Vestergade 10 Odense}" "${3:-Centrumpladsen 1 Svendborg}"
