#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
python -m rat_monitor.daemon --simulate

