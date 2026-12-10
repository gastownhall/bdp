#!/bin/sh
# Check a BDP service against the `get` with relationships proposal (README.md).
# Usage: ./check-service.sh <service-url> <id of a resource that has relationships>
# Needs curl and jq. Prints one line per check; exits 1 if any failed.
S=${1:?service url}; ID=${2:?resource id}
fail=0
ok()  { echo "ok    $1"; }
bad() { echo "FAIL  $1"; fail=1; }
get() { curl -s -G "$S/$ID" --data-urlencode "select=$1" ${2:+--data-urlencode "$2"}; }
code() { curl -s -o /dev/null -w '%{http_code}' -G "$1" --data-urlencode "select=$2" ${3:+--data-urlencode "$3"}; }

caps=$(curl -s "$S/sys/capabilities" | jq -c '(.body // .).core.get')
[ "$(echo "$caps" | jq -r '.relationships')" = true ] && ok "advertises core.get.relationships" || bad "core.get.relationships is not true: $caps"
far=$(echo "$caps" | jq -r '.relationshipsFar // false')

a=$(get '{"outbound":{},"inbound":{}}')
echo "$a" | jq -e '.id.id and .type and (.outbound.total|type=="number") and (.outbound.items|type=="array") and (.inbound.total|type=="number") and (.inbound.items|type=="array")' >/dev/null \
  && ok "both clauses: the resource, plus outbound and inbound, each with total and items" || bad "both clauses: want outbound and inbound, each {total, items}"
echo "$a" | jq -e '[(.outbound.items // [])[], (.inbound.items // [])[]] | length > 0 and all(.type and .id.id and .far.id)' >/dev/null \
  && ok "each item has type, id and far" || bad "each item wants type, id.id and far.id (and the resource wants at least one relationship)"

a=$(get '{"outbound":{}}')
echo "$a" | jq -e 'has("outbound") and (has("inbound")|not)' >/dev/null && ok "a clause that was not asked for is absent" || bad "asked for outbound only: inbound must be absent"

a=$(get '{"outbound":{"limit":0},"inbound":{"limit":0}}')
echo "$a" | jq -e '(.outbound.items|length)==0 and (.inbound.items|length)==0 and (.outbound.total + .inbound.total) > 0' >/dev/null \
  && ok "limit 0 returns the totals and no items" || bad "limit 0: want empty items and the true totals"

a=$(get '{"outbound":{"limit":1},"inbound":{"limit":1}}')
echo "$a" | jq -e '(.outbound.items|length)<=1 and (.inbound.items|length)<=1' >/dev/null && ok "limit caps the items" || bad "limit 1 returned more than one item"

if [ "$far" = true ]; then
  a=$(get '{"outbound":{"far":{"include":["/body/title"]}},"inbound":{"far":{"include":["/body/title"]}}}')
  echo "$a" | jq -e '[(.outbound.items // [])[], (.inbound.items // [])[]] | map(select(.rep)) | length > 0 and all(.rep.id.id and .rep.type)' >/dev/null \
    && ok "far: each readable far end comes back as rep, with its id and type" || bad "far: want rep with id and type on the items"
else
  [ "$(code "$S/$ID" '{"outbound":{"far":{"include":["/body/title"]}}}')" = 400 ] && ok "far is refused (relationshipsFar is not advertised)" || bad "far is not advertised, so a far clause wants a 400"
fi

rev=$(curl -s "$S/$ID" | jq -r '.id.rev // empty')
if [ -n "$rev" ]; then
  [ "$(code "$S/$ID" '{"outbound":{}}' "revision=$rev")" = 400 ] && ok "a pinned read with a clause is refused" || bad "a pinned read with a clause wants a 400"
fi
[ "$(code "$S/-/list" '{"outbound":{}}')" = 400 ] && ok "list with a clause is refused" || bad "list with a clause wants a 400"
exit $fail
