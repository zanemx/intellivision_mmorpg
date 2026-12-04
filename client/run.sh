#!/bin/sh
set -eu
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
    SDL_AUDIODRIVER=${SDL_AUDIODRIVER:-pulseaudio} "$emulator" -z3 "--fujinet=$endpoint" "$@" \
        -e "$client_dir/bios/miniexec.bin" -g "$client_dir/bios/minigrom.bin" \
        "$client_dir/intv-fujinet-controller.bin"
}

if [ -n "${FUJINET_BOIP:-}" ]; then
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
endpoint=127.0.0.1:19852
if ss -H -ltn '( sport = :19852 or sport = :19853 )' | grep -q .; then
    echo "Local FujiNet ports 19852/19853 are already in use. Close the other instance or set FUJINET_BOIP." >&2
    exit 1
fi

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
mkdir "$work/sd"
printf '[BOIP]\nenabled=1\nhost=127.0.0.1\nport=19852\n' > "$work/fnconfig.ini"
(
    cd -- "$(dirname -- "$backend")"
    exec "$backend" -u http://127.0.0.1:19853/ -c "$work/fnconfig.ini" -s "$work/sd"
) > "$work/backend.log" 2>&1 &
backend_pid=$!

attempt=0
until ss -H -ltn "sport = :19852" | grep -Fq "$endpoint"; do
    if ! kill -0 "$backend_pid" 2>/dev/null || [ "$attempt" -ge 30 ]; then
        echo "The local FujiNet backend did not start:" >&2
        tail -15 "$work/backend.log" >&2
        exit 1
    fi
    attempt=$((attempt + 1))
    sleep 0.2
done
launch "$@"
