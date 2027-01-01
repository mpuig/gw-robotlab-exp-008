#!/bin/sh
set -eu
case "${1:-}" in ''|*[!A-Za-z0-9_-]*) exit 2;; esac
out="$PWD/runs/integration-$1"
mkdir -p runs
mkdir "$out"
set -- -v "$out:/out"
for item in cell.py pilot.py process_pilot.py stack transport upstream integration; do
    set -- "$@" -v "$PWD/$item:/bench/$item:ro"
done
docker run --rm --network none --cpus=2 --memory=2g "$@" gw008:integration bash -ec '
    sh stack/compile.sh
    timeout 150 /opt/bench/bin/python -m integration.run /out
    timeout 30 /opt/bench/bin/python -m integration.check_bag
    ros2 bag info /out/bag'
