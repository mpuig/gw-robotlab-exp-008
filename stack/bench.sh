#!/bin/sh
# Run from the repository root. Never bind the home directory or the Docker socket.
set -eu
case "${1:-}" in
  build)
    context=$(mktemp -d)
    trap 'rm -rf "$context"' EXIT
    cp transport/requirements.txt "$context/"
    docker build -t gw008:dev -f stack/Dockerfile "$context"
    ;;
  run)
    dest=${2:?pass a fresh directory under runs/}
    case "$dest" in *[!A-Za-z0-9_-]*) exit 2;; esac
    mkdir -p runs
    mkdir "runs/$dest"
    src=$(mktemp -d)
    trap 'rm -rf "$src"' EXIT
    mkdir "$src/transport"
    cp -R stack upstream "$src/"
    cp cell.py pilot.py process_pilot.py "$src/"
    cp transport/*.py "$src/transport/"
    docker run --rm --network none --cpus=3 --memory=3g \
      -v "$src:/bench:ro" -v "$PWD/runs/$dest:/out" gw008:dev bash -ec '
        sh stack/compile.sh
        /opt/bench/bin/python -m stack.check_cycle
        echo /usr/lib/python3/dist-packages > /opt/bench/lib/python3.12/site-packages/system.pth
        /opt/bench/bin/python -m stack.run /out/trace'
    ;;
  *) echo 'Usage: sh stack/bench.sh build | run NAME' >&2; exit 2;;
esac
