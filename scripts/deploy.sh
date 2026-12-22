#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${BACKEND_IMAGE:?Set BACKEND_IMAGE}" "${GATEWAY_IMAGE:?Set GATEWAY_IMAGE}"
docker stack config -c infra/swarm.yaml >/dev/null
# Prefetch images so registry/architecture errors are reported before deployment.
docker pull "$BACKEND_IMAGE"
docker pull "$GATEWAY_IMAGE"
docker stack deploy --with-registry-auth -c infra/swarm.yaml orders
for i in {1..90}; do
  state="$(docker stack services orders --format '{{.Name}} {{.Replicas}} {{.Image}}')"
  printf '%s\n' "$state"
  if [[ $(echo "$state" | grep -Ec '^orders_(orders|delivery) 2/2 ') == 2 && $(echo "$state" | grep -Ec '^orders_(db|gateway|redis) 1/1 ') == 3 ]]; then
    ready=true
    for svc in orders delivery gateway; do
      expected="$BACKEND_IMAGE"
      count=2
      if [ "$svc" = gateway ]; then expected="$GATEWAY_IMAGE"; count=1; fi
      tasks="$(docker service ps --filter desired-state=running --format '{{.Image}} {{.CurrentState}}' "orders_$svc")"
      if ! printf '%s\n' "$tasks" | awk -v ref="$expected" -v count="$count" '
        NF { split($1,a,"@"); if(a[1]!=ref || $2!="Running") exit 1; n++ }
        END {if(n!=count) exit 1}'; then ready=false; fi
    done
    if "$ready"; then
      echo "All seven tasks running; validating HTTP against deployed images."
      python3 scripts/smoke.py
      docker stack services orders
      exit 0
    fi
  fi
  sleep 4
done
docker stack ps orders --no-trunc
exit 1
