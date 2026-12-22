#!/bin/sh
# Turns every MERLIN_MCP_<ID>_TOKEN from .env.agents into one line "token -> ID" for nginx, then starts it.
# Messages name the variable, never its value.
set -eu
umask 077
map=/etc/nginx/agents.map
: > "$map"
fail() { echo "[gateway] $1" >&2; exit 1; }

[ ${#MERLIN_INGEST_SECRET} -ge 16 ] || fail "Set MERLIN_INGEST_SECRET in .env"
names=$(env | sed -n 's/^\(MERLIN_MCP_[A-Z0-9_]*_TOKEN\)=.*/\1/p' | sort)
for name in $names; do
  eval "token=\$$name"
  id=${name#MERLIN_MCP_}; id=${id%_TOKEN}
  [ -n "$token" ] || continue
  case $token in *[!A-Za-z0-9_-]*) fail "$name may only hold letters, digits, _ and -" ;; esac
  [ ${#token} -ge 32 ] && [ ${#token} -le 128 ] || fail "$name must be 32 to 128 characters"
  if grep -qiF "\"$token\"" "$map"; then fail "$name is the same as another agent's token"; fi
  echo "\"$token\" \"$id\";" >> "$map"
  unset "$name"
done
[ -s "$map" ] || fail "No agent has a token yet: run  python tools/agents.py rotate --all"
echo "[gateway] $(wc -l < "$map") agents have a token"
exec /docker-entrypoint.sh nginx -g "daemon off;"
