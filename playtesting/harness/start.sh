#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/../.."
profile=${1:-rook}
case "$profile" in *[!a-zA-Z0-9_-]*|'') exit 2;; esac
base=$PWD/playtesting/state/local
if [ ! -r "$base/pad.so" ]; then
    echo "Run sh playtesting/harness/lab.sh setup first." >&2
    exit 1
fi
port=28743
if [ "${QA_AUDIENCE:-0}" = 1 ]; then port=28744; fi
origin=http://127.0.0.1:$port
# The normal launcher defaults to the public realm. Refuse any other list.
python3 - "$origin" <<'CHECK'
import re, sys
from urllib.request import build_opener, ProxyHandler
local = build_opener(ProxyHandler({}))
with local.open(sys.argv[1] + "/v1/realms", b"x", timeout=3) as response:
    if not re.fullmatch(rb"101[0-9]{2}PLAYTEST    ", response.read()):
        raise SystemExit("The local PLAYTEST realm is not running")
CHECK
export QA_PAD=$base/$profile XDG_DATA_HOME=$base/profiles XDG_RUNTIME_DIR=$base
mkdir -p "$QA_PAD"
exec 7>"$QA_PAD/lock"
flock -n 7 || exit 1
[ -p "$QA_PAD/pad" ] || mkfifo "$QA_PAD/pad"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy SDL_RENDER_DRIVER=software
export INTV_VIRTUAL_CONTROLLER=0 LD_PRELOAD="$base/pad.so"
unset FUJINET_BOIP FUJINET_LOG http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY INTV_SERVER_URL
exec client/run.sh --server "$origin" --profile "$profile" -z1 >> "playtesting/logs/$profile.log" 2>&1
