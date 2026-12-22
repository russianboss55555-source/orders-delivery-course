#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
cluster=orders-lab
context="kind-$cluster"
if ! kind get clusters | grep -Fxq "$cluster"; then
  kind create cluster --name "$cluster" --config infra/kind.yaml --wait 150s
fi
tag="lab-$(date +%s)"
backend="orders-backend:$tag"
gateway="orders-gateway:$tag"
docker build -t "$backend" .
docker build -t "$gateway" web
kind load docker-image "$backend" "$gateway" --name "$cluster"
k(){ kubectl --context "$context" -n orders-demo "$@"; }
kubectl --context "$context" create namespace orders-demo --dry-run=client -o yaml | kubectl --context "$context" apply -f -
sed -e "s|BACKEND_IMAGE_PLACEHOLDER|$backend|g" -e "s|GATEWAY_IMAGE_PLACEHOLDER|$gateway|g" -e '/^      imagePullSecrets:$/d' -e '/^      - name: registry-credentials$/d' infra/kubernetes.yaml | k apply -f -
for i in statefulset/db statefulset/redis deployment/orders deployment/delivery deployment/gateway; do k rollout status "$i" --timeout=240s; done
k get pods,services,pvc -o wide
echo 'http://127.0.0.1:8081 — Ctrl+C to stop port forwarding'
k port-forward service/gateway 8081:80
