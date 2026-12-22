#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose config --quiet
docker compose build orders gateway
docker compose up -d --no-build
python3 scripts/smoke.py
docker compose ps
