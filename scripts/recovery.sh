#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
docker compose ps
python3 scripts/smoke.py
out="orders-$(date +%Y%m%d-%H%M%S).dump"
target="audit_$(date +%s)"
docker compose exec -T db pg_dump -Fc -U course -d orders > "$out"
docker compose exec -T db createdb -U course "$target"
docker compose exec -T db pg_restore --exit-on-error -U course -d "$target" < "$out"
echo "Backup: $out. Restored copy: $target."
docker compose exec -T db psql -U course -d "$target" -c 'SELECT status, count(*) FROM deliveries GROUP BY status;'
