#!/bin/sh
# Seed six issues and seven edges for trying bd show's relationships.
# Usage: ./seed-edges.sh [service-url]   (default: http://127.0.0.1:56587)
# The service must take Core create with a client-proposed id.
#        HUB=1 ./seed-edges.sh           also one issue that 60 closed tasks depend on
S=${1:-http://127.0.0.1:56587}
mk() { curl -s -o /dev/null -w "%{http_code} $1\n" -X POST "$S/-/create" -H 'content-type: application/json' -d "$2"; }
issue() { mk "$1" "{\"type\":\"issue/$2\",\"requestedId\":{\"kind\":\"exact\",\"value\":\"$1\"},\"body\":$3}"; }
edge() { mk "$1 -$2-> $3" "{\"type\":\"rel/dependency/$2\",\"requestedId\":{\"kind\":\"exact\",\"value\":\"edges/$1.$2.$3\"},\"body\":{\"source\":{\"id\":\"$1\"},\"target\":{\"id\":\"$3\"}}}"; }

issue imp-epic   epic '{"title":"Ship the importer","status":"open","priority":1}'
issue imp-parse  task '{"title":"Parse the file","status":"closed","priority":1,"closedAt":"2026-12-09T21:30:00Z"}'
issue imp-write  task '{"title":"Write rows","status":"open","priority":2}'
issue imp-schema bug  '{"title":"Schema is wrong","status":"open","priority":0}'
issue imp-docs   task '{"title":"Document the importer","status":"open","priority":3}'
issue imp-old    task '{"title":"Old importer notes","status":"open","priority":4}'

edge imp-write  blocks          imp-parse
edge imp-write  blocks          imp-schema
edge imp-docs   blocks          imp-write
edge imp-write  related         imp-old
edge imp-schema discovered-from imp-write
edge imp-parse  parent-child    imp-epic
edge imp-write  parent-child    imp-epic

if [ -n "$HUB" ]; then
  issue hub-1 task '{"title":"The thing everything waited on","status":"open","priority":1}'
  for n in $(seq -w 1 60); do
    issue "hub-t$n" task "{\"title\":\"Waited on the hub, $n\",\"status\":\"closed\",\"priority\":3,\"closedAt\":\"2026-12-09T21:30:00Z\"}" >/dev/null
    edge "hub-t$n" blocks hub-1 >/dev/null
  done
  echo "hub-1 and 60 closed tasks that depend on it"
fi
