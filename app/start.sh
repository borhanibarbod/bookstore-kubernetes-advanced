#!/bin/sh
set -eu
if [ "$1" = gunicorn ]; then
    mkdir -p /tmp/bookstore-metrics
    rm -f /tmp/bookstore-metrics/*.db
    export PROMETHEUS_MULTIPROC_DIR=/tmp/bookstore-metrics
fi
exec "$@"
