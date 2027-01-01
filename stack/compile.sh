#!/bin/sh
set -eu
mkdir -p /tmp/plc
cd /tmp/plc
/opt/matiec/iec2c -I /opt/matiec/lib /bench/stack/order.st
cc -O2 -fPIC -shared -I /opt/matiec/lib/C -I . /bench/stack/adapter.c -lm -o cycle.so
