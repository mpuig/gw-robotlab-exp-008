#!/bin/sh
set -eu
name=${1:?new run name}
case "$name" in *[!A-Za-z0-9_-]*) exit 2;; esac
mkdir -p runs
mkdir "runs/$name"
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
mkdir "$src/transport"
cp -R upstream stack formal "$src/"
cp transport/*.py "$src/transport/"
cp cell.py pilot.py process_pilot.py "$src/"
docker run --rm --cpus=2 --memory=3g --network none -v "$src:/bench:ro" -v "$PWD/runs/$name:/out" gw008:dev bash -ec '
  cd /tmp
  /opt/matiec/iec2c -I /opt/matiec/lib /bench/formal/policy.st
  cc -O2 -shared -fPIC -I /opt/matiec/lib/C -I . /bench/formal/policy.c -lm -o policy.so
  cd /bench
  echo /usr/lib/python3/dist-packages > /opt/bench/lib/python3.12/site-packages/system.pth
  /opt/bench/bin/python -m formal.matrix'
