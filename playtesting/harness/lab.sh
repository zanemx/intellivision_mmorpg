#!/bin/sh
# Disposable Unix-socket cluster, independent of the developer's active realm.
set -eu
umask 077
cd "$(dirname "$0")/../.."
base=$PWD/playtesting/state/local
mkdir -p "$base" playtesting/logs playtesting/recordings playtesting/screenshots
export PGHOST=$base PGPORT=55374
unset PGSERVICE PGHOSTADDR PGDATABASE PGUSER PGOPTIONS INTV_DAY_SECONDS INTV_NIGHT_SECONDS
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
python=server/.venv/bin/python
case ${1:-help} in
  setup)
    cc -O2 -Wall -shared -fPIC playtesting/harness/pad.c -o "$base/pad.next" $(sdl2-config --cflags --libs) -ldl
    mv "$base/pad.next" "$base/pad.so"
    if [ ! -f "$base/data/PG_VERSION" ]; then
      initdb --locale=C -E UTF8 -D "$base/data"
    fi
    pg_ctl -D "$base/data" status >/dev/null || pg_ctl -D "$base/data" -l "$base/pg.log" \
        -o "-k '$base' -p 55374 -c listen_addresses=''" start
    if ! psql -d postgres -Atc "SELECT datname FROM pg_database" | grep -qx field; then
      createdb field
    fi
    INTV_DATABASE_URL="host='$base' port=55374 dbname=field" "$python" server/migrate.py ;;
  serve)
    unset QA_AUDIENCE
    exec "$python" playtesting/harness/realm.py >>playtesting/logs/realm.log 2>&1 ;;
  audience)
    if ! psql -d postgres -Atc "SELECT datname FROM pg_database" | grep -qx audience; then
      createdb audience
    fi
    INTV_DATABASE_URL="host='$base' port=55374 dbname=audience" "$python" server/migrate.py
    export QA_AUDIENCE=1
    exec "$python" playtesting/harness/realm.py >>playtesting/logs/audience.log 2>&1 ;;
  smoke)
    # test_realm assumes empty tables. Keep both field and prior runs intact.
    database=smoke_$(date +%s)_$$
    createdb "$database"
    unset INTV_REALMS_PATH INTV_REALM_NAME INTV_NIGHT_SECONDS
    export INTV_DATABASE_URL="host='$base' port=55374 dbname=$database" PARALELLIA_TEST_DATABASE=1
    export WORLD_PATH="$PWD/world"
    "$python" server/migrate.py
    cd server
    exec .venv/bin/python -m unittest discover ;;
  stop-db)
    pg_ctl -D "$base/data" stop ;;
  *) echo "Usage: sh playtesting/harness/lab.sh setup|serve|audience|smoke|stop-db" >&2; exit 2 ;;
esac
