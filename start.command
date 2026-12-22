#!/bin/bash
set -eu
cd "$(dirname "$0")"
docker info >/dev/null || { echo "Запустите Docker Desktop и дождитесь готовности."; exit 1; }
docker compose config --quiet
docker compose build orders gateway
docker compose up -d --no-build
docker compose ps
echo "Ожидаем готовности сервисов..."
ready=false
for attempt in {1..120}; do
  if curl -fsS --max-time 2 http://127.0.0.1:8080/api/health/orders >/dev/null 2>&1 && curl -fsS --max-time 2 http://127.0.0.1:8080/api/health/delivery >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 2
done
if [ "$ready" != true ]; then
  docker compose logs --tail=40
  echo "Сервисы не готовы. Проверьте вывод выше."
  exit 1
fi
echo 'Откройте http://127.0.0.1:8080'
if command -v open >/dev/null && [ "$(uname)" = Darwin ]; then open http://127.0.0.1:8080; fi
