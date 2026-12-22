# Система управления заказами и доставками

Учебный стенд для курсовой работы. Пять сервисов: gateway (Nginx и веб-интерфейс), orders, delivery, db (PostgreSQL), redis (Redis Streams). Сервис orders сохраняет заказ и публикует уведомление. Сервис delivery регистрирует доставку и даёт менять статус в разрешённом порядке. Все демонстрационные данные вымышлены.

## Быстрый старт на MacBook

1. Установить и запустить Docker Desktop.
2. Скачать репозиторий через Code → Download ZIP или клонировать его.
3. Открыть Terminal, перейти в папку проекта и выполнить:

~~~sh
bash start.command
~~~

Откроется панель по адресу http://127.0.0.1:8080. Для проверки выполнить `python3 scripts/smoke.py`. Для остановки с сохранением данных — `docker compose down`.

> Учебная конфигурация: используйте только демонстрационные данные. Пароль базы задан для изолированного стенда; сервисы БД и Redis не публикуются наружу. Для промышленной установки нужны аутентификация, секреты и защищённый сетевой доступ.

## Локальный запуск

Требуются Docker Engine или Docker Desktop с Compose v2 и Python 3.10+ для сценария проверки.

~~~sh
docker compose config --quiet
docker compose build orders gateway
docker compose up -d --no-build
docker compose ps
python3 scripts/smoke.py
~~~

Открыть http://127.0.0.1:8080. Создать заказ, дождаться назначения доставки, выбрать «Передать курьеру», затем «Подтвердить доставку». Пример запуска автоматической проверки приведён выше. Для двух запущенных напрямую API можно передать параметры --orders и --delivery с адресами процессов.

~~~sh
docker compose logs --tail=80 gateway orders delivery db redis
docker compose down
~~~

Обычный down сохраняет тома. Команда down -v удаляет тома тестового проекта и применяется только при намеренной очистке.

### Практическая демонстрация
В macOS и Linux запустить из корня проекта `bash start.command`. В Windows открыть `start.cmd`, Python-команды выполнять через `py -3` вместо `python3`. Первой сборке нужен доступ в интернет. Для запуска только браузерной панели Python на компьютере не требуется.

- `python3 scripts/seed.py` добавляет три примера со статусами «Назначена», «В пути» и «Доставлено».
- `bash scripts/verify.sh` проверяет синтаксис, собирает проект, запускает его и выполняет 10 групп HTTP-тестов. Отдельно можно выполнить `python3 scripts/smoke.py`. Каждая проверка создаёт два тестовых заказа.
- `python3 scripts/acceptance.py` останавливает delivery в текущем проекте, ждёт 11,5 секунды и запускает его снова. Запускать только на тестовом стенде, без параллельной работы других операторов. При ручном прерывании проверить `docker compose start delivery` и `docker compose restart gateway`.
- `bash scripts/recovery.sh` выполняет HTTP-тесты и сохраняет резервную копию. Данные восстанавливаются в отдельную базу audit_<время>. Для PowerShell использовать Git Bash или WSL. В Windows команды с перенаправлением бинарного дампа выполнять в Bash.
- `docker compose down` перед началом работы со Swarm освободит порт 8080. Данные в томах сохранятся.
- Для чтения поставляемой копии выполните в Bash из корня проекта при запущенном Compose: `docker compose exec -T db createdb -U course audit_demo && docker compose exec -T db pg_restore -U course -d audit_demo --exit-on-error < evidence/demo.dump`. Используйте новое имя базы при повторении.

## Docker Swarm

На менеджере, где доступен Docker:

~~~sh
docker swarm init --advertise-addr MANAGER_IP
docker node ls
docker node update --label-add orders_data=true MANAGER_NODE
~~~

Для многоузлового стенда присоединить worker-узлы по выданной Swarm команде. Менеджер должен оставаться доступным для запуска задач при размещении данных на нём. Для предварительного учебного запуска допустим один узел. Такой режим демонстрирует оркестрацию на одном хосте. Для проверки размещения между узлами нужен worker и рабочая overlay-сеть.

Образы BACKEND_IMAGE и GATEWAY_IMAGE должны быть доступны каждому узлу. Взять точные теги из успешного задания publish или самостоятельно собрать и опубликовать оба образа. Подставить свои значения вместо OWNER, REPO и COMMIT_SHA.

~~~sh
export BACKEND_IMAGE=ghcr.io/owner/repo-backend:COMMIT_SHA
export GATEWAY_IMAGE=ghcr.io/owner/repo-gateway:COMMIT_SHA
docker stack config -c infra/swarm.yaml
docker stack deploy --with-registry-auth -c infra/swarm.yaml orders
docker stack services orders
docker service ps orders_orders
python3 scripts/smoke.py
~~~

Для закрытых образов перед запуском войти в GHCR с правом чтения пакетов. Порт 8080 в Swarm доступен по правилам ingress на узлах, поэтому развёртывать демонстрационный стенд в изолированной сети с контролируемым доступом. Пароль базы в конфигурации задан для учебного окружения. Для общей среды заменить его, настроить секреты и ограничить внешний доступ.

Для автономной проверки на машинах одинаковой архитектуры можно предварительно выполнить на менеджере `docker compose build orders gateway`, затем `docker compose pull db redis`. Сохранить образы командой `docker save -o images.tar orders-backend:local orders-gateway:local postgres:16-alpine redis:7.4-alpine`. Передать images.tar на каждый рабочий узел и выполнить `docker load -i images.tar`. После присоединения узлов и установки метки, на менеджере запустить:

~~~sh
export BACKEND_IMAGE=orders-backend:local GATEWAY_IMAGE=orders-gateway:local
docker stack deploy --resolve-image never -c infra/swarm.yaml orders
docker stack ps orders
docker stack services orders
python3 scripts/smoke.py
~~~

Проверять после выхода на 1/1 для gateway, db и redis, 2/2 для orders и delivery. Команда `docker stack rm orders` удаляет учебный стек. Для кластера с разными архитектурами потребуются образы для каждой платформы. Образы GitHub Actions публикуются для Linux AMD64 и ARM64. На Mac с Apple Silicon можно использовать локальную сборку или опубликованные ARM64-образы.

## Kubernetes

Упрощённый вариант с локальной сборкой подходит для Mac с Docker Desktop, kind и kubectl. Из корня проекта выполнить `bash scripts/kind.sh`. Будет создан отдельный кластер orders-lab (либо повторно использован одноимённый учебный кластер) с одним управляющим и двумя рабочими узлами. Дождаться сообщения о перенаправлении порта 8081. Во втором окне выполнить `python3 scripts/smoke.py --gateway http://127.0.0.1:8081`. При необходимости выполнить `kubectl --context kind-orders-lab -n orders-demo get pods -o wide`. Перенаправление прерывается Ctrl+C. Стандартный сетевой плагин kind может не обеспечивать применение NetworkPolicy. Для проверки изоляции нужен поддерживающий политики CNI. Команда `kind delete cluster --name orders-lab` удаляет учебный кластер вместе с данными, использовать только после сохранения результатов.

### Вариант установки из реестра

Требуются доступ к кластеру, kubectl и StorageClass для двух заявок на постоянное хранилище. При поддержке NetworkPolicy сетевым плагином применяются правила из манифеста. Развёртывание выполняется в отдельном namespace.

~~~sh
kubectl create namespace orders-demo
~~~

Для закрытых пакетов создать Secret registry-credentials в namespace orders-demo с учётными данными чтения GHCR. Для публичных образов секрет можно убрать из шаблонов Pod. BACKEND_IMAGE и GATEWAY_IMAGE берутся из того же реестра.

~~~sh
sed -e "s|BACKEND_IMAGE_PLACEHOLDER|$BACKEND_IMAGE|g" \
    -e "s|GATEWAY_IMAGE_PLACEHOLDER|$GATEWAY_IMAGE|g" infra/kubernetes.yaml \
    | kubectl -n orders-demo apply -f -
kubectl -n orders-demo get pods,services,pvc
kubectl -n orders-demo rollout status deployment/orders --timeout=120s
kubectl -n orders-demo rollout status deployment/delivery --timeout=120s
kubectl -n orders-demo rollout status deployment/gateway --timeout=120s
kubectl -n orders-demo port-forward service/gateway 8081:80
~~~

Во втором терминале выполнить python3 scripts/smoke.py --gateway http://127.0.0.1:8081.

## GitHub Actions: CI/CD

После загрузки исходников в корень репозитория любой push в `main` автоматически запускает workflow **Build test and deploy**:

1. **verify** — проверка конфигурации, сборка двух образов, запуск пяти сервисов Docker Compose, 10 групп HTTP-тестов и проверка восстановления после остановки delivery.
2. **publish** — публикация двух контейнерных образов в GitHub Container Registry (GHCR) для Linux AMD64 и ARM64, с тегом SHA коммита.
3. **deploy** — создание временного одноузлового Docker Swarm на GitHub-hosted runner, развёртывание опубликованных образов, проверка всех семи задач и повторный HTTP-тест. Протокол сохраняется как артефакт `swarm-deployment`. После проверки временный стенд удаляется.
4. **deploy_target** — дополнительное ручное развёртывание на постоянном Linux-менеджере. Требует отдельного доверенного private-репозитория, runner с метками `self-hosted, linux, swarm`, переменной Actions `ENABLE_SWARM_DEPLOY=true`, настроенного Swarm, помеченного узла данных и параметра `deploy` при ручном запуске. Для публичного репозитория этот шаг отключён.

Pull request выполняет только проверку. Результаты доступны на вкладке **Actions**. Одноузловая CI-проверка подтверждает автоматическую поставку и семь контейнерных задач, а не размещение на двух физических узлах. Многоузловой стенд запускается по инструкции Docker Swarm выше.

GitHub хранит исходный код и выполняет CI/CD, но временный runner не предоставляет постоянный публичный веб-сайт. Для демонстрации интерфейса на MacBook запусти Docker Desktop и команды из раздела «Локальный запуск», затем открой http://127.0.0.1:8080. ARM64-образы публикуются для совместимости с Apple Silicon.

## Порядок сбора результатов

1. Записать вывод docker compose ps после запуска.
2. Зафиксировать фактическое размещение задач docker stack services orders и docker service ps orders_orders.
3. Зафиксировать состояния Pod, Service и PVC после запуска манифеста Kubernetes.
4. Сохранить лог GitHub Actions с точным тегом образов и вывод smoke.py после развёртывания.


В каталоге evidence сохранены журналы первоначальных испытаний и варианты манифестов виртуальных машин. Актуальные результаты CI/CD см. во вкладке Actions. Для обычного запуска используйте основной docker-compose.yaml.
