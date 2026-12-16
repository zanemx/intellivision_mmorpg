#!/bin/sh
set -eu
umask 077
profile=default
server=${INTV_SERVER_URL:-https://paralellia.73-114-44-177.sslip.io}
local_options=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --profile|--server)
            if [ "$#" -lt 2 ]; then echo "$1 needs a value" >&2; exit 2; fi
            if [ "$1" = --profile ]; then profile=$2; else server=$2; fi
            local_options=1
            shift 2
            ;;
        *) break ;;
    esac
done
client_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tools_dir=$(CDPATH= cd -- "$client_dir/../.." && pwd)
default_emulator=$tools_dir/fujinet-jzintv/bin/jzintv
if [ ! -x "$default_emulator" ]; then default_emulator=jzintv; fi
emulator=${JZINTV_FUJINET:-$default_emulator}

if ! command -v "$emulator" >/dev/null 2>&1 || ! "$emulator" --help 2>&1 | grep -q -- '--fujinet'; then
    echo "Set JZINTV_FUJINET to a FujiNet-enabled jzIntv executable (see client/README.md)." >&2
    exit 1
fi

launch() {
    SDL_AUDIODRIVER=${SDL_AUDIODRIVER:-pulseaudio} python3 "$client_dir/desktop_emulator.py" "$profile" "$emulator" -z3 "--fujinet=$endpoint" \
        "--kbdhackfile=$client_dir/controller/usb-controller.kbd" "$@" \
        -e "$client_dir/bios/miniexec.bin" -g "$client_dir/bios/minigrom.bin" \
        "$client_dir/intv-fujinet-controller.bin"
}

if [ -n "${FUJINET_BOIP:-}" ]; then
    if [ "$local_options" = 1 ] || [ -n "${INTV_SERVER_URL:-}" ]; then
        echo "Configure the profile and server on the external FujiNet adapter, or unset FUJINET_BOIP." >&2
        exit 2
    fi
    endpoint=$FUJINET_BOIP
    launch "$@"
    exit
fi

backend=${FUJINET_PC:-$tools_dir/fujinet-firmware/build-rs232/fujinet}
if ! command -v "$backend" >/dev/null 2>&1 || ! command -v ss >/dev/null 2>&1; then
    echo "Set FUJINET_PC to the RS232 FujiNet executable (Linux needs ss), or set FUJINET_BOIP to an existing backend." >&2
    exit 1
fi
backend=$(command -v "$backend")
case "$backend" in /*) ;; *) backend=$(pwd)/$backend ;; esac
sd=$(python3 "$client_dir/profile.py" "$profile" "$server")
exec 8<"$sd"
if ! flock -n 8; then
    echo "Profile '$profile' is already running on this server. Choose another --profile." >&2
    exit 1
fi

# Hold a lock on each selected port pair so simultaneous launches cannot share an adapter.
lock_dir=${XDG_RUNTIME_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/intellivision-mmorpg}/intv-adapters
mkdir -p "$lock_dir"
port=19852
while [ "$port" -lt 19952 ]; do
    http_port=$((port + 1))
    exec 9>"$lock_dir/$port"
    if flock -n 9 && ! ss -H -ltn "( sport = :$port or sport = :$http_port )" | grep -q .; then
        break
    fi
    port=$((port + 2))
done
if [ "$port" -ge 19952 ]; then
    echo "No free local FujiNet port pair." >&2
    exit 1
fi
endpoint=127.0.0.1:$port
work=$(mktemp -d "${TMPDIR:-/tmp}/intv-fujinet.XXXXXX")
backend_pid=
cleanup() {
    if [ -n "$backend_pid" ]; then
        kill "$backend_pid" 2>/dev/null || :
        wait "$backend_pid" 2>/dev/null || :
    fi
    if [ -n "${FUJINET_LOG:-}" ] && [ -f "$work/backend.log" ]; then
        cp "$work/backend.log" "$FUJINET_LOG" || :
    fi
    rm -rf -- "$work"
}
trap cleanup 0
trap 'exit 130' INT
trap 'exit 143' TERM
printf '[BOIP]\nenabled=1\nhost=127.0.0.1\nport=%s\n' "$port" > "$work/fnconfig.ini"
(
    cd -- "$(dirname -- "$backend")"
    exec "$backend" -u "http://127.0.0.1:$http_port/" -c "$work/fnconfig.ini" -s "$sd"
) > "$work/backend.log" 2>&1 &
backend_pid=$!

attempt=0
# Two launchers can pass the initial port check together. Connect only to
# the adapter that owns this profile's SD directory.
until ss -H -ltnp "sport = :$port" | grep -F "$endpoint" | grep -Fq "pid=$backend_pid,"; do
    if ! kill -0 "$backend_pid" 2>/dev/null || [ "$attempt" -ge 30 ]; then
        echo "The local FujiNet backend did not start:" >&2
        tail -15 "$work/backend.log" >&2
        exit 1
    fi
    attempt=$((attempt + 1))
    sleep 0.2
done
launch "$@"
