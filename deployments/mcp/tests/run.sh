#!/usr/bin/env bash
# Checks who the MCP server lets in, against a throwaway Plane with an empty
# database on an internal network. Needs the plane-api and plane-mcp-club images.
set -u
cd "$(dirname "$0")"
clean(){ docker rm -fv mcptest-mcp mcptest-api mcptest-db mcptest-redis mcptest-mq >/dev/null 2>&1; docker network rm mcptest >/dev/null 2>&1; }
trap clean EXIT; clean
docker network create --internal mcptest >/dev/null
docker run -d --name mcptest-db --network mcptest -e POSTGRES_PASSWORD=t -e POSTGRES_USER=t -e POSTGRES_DB=t postgres:15.7-alpine >/dev/null
docker run -d --name mcptest-redis --network mcptest valkey/valkey:7.2.11-alpine >/dev/null
docker run -d --name mcptest-mq --network mcptest -e RABBITMQ_DEFAULT_USER=t -e RABBITMQ_DEFAULT_PASS=t -e RABBITMQ_DEFAULT_VHOST=t rabbitmq:3.13.6-management-alpine >/dev/null
docker run -d --name mcptest-api --network mcptest --network-alias api -v $PWD/seed.py:/tmp/seed.py:ro \
 -e DATABASE_URL=postgresql://t:t@mcptest-db:5432/t -e REDIS_URL=redis://mcptest-redis:6379/ -e SECRET_KEY=test-only-secret-key-not-used-anywhere-else \
 -e RABBITMQ_HOST=mcptest-mq -e RABBITMQ_PORT=5672 -e RABBITMQ_USER=t -e RABBITMQ_PASSWORD=t -e RABBITMQ_VHOST=t -e API_KEY_RATE_LIMIT=1000/minute -e WEB_URL=http://localhost -e DEBUG=0 \
 --entrypoint sh plane-api -c 'python manage.py wait_for_db && python manage.py migrate --noinput >/dev/null && python manage.py shell < /tmp/seed.py && echo READY && exec gunicorn -w 2 -k uvicorn.workers.UvicornWorker plane.asgi:application --bind 0.0.0.0:8000' >/dev/null
docker run -d --name mcptest-mcp --network mcptest --read-only --tmpfs /tmp --cap-drop ALL -e HOME=/tmp -e PLANE_INTERNAL_BASE_URL=http://api:8000 -e LOG_PAYLOADS=false plane-mcp-club >/dev/null
for i in $(seq 90); do docker logs mcptest-api 2>&1 | grep -q "Application startup complete" && break; sleep 3; done
SEED=$(docker logs mcptest-api 2>&1 | sed -n 's/^.*SEED{/{/p' | head -1)
[ -z "$SEED" ] && { echo "SEED FAILED"; docker logs mcptest-api 2>&1 | tail -30; exit 1; }
chk(){ docker run --rm --network mcptest -v $PWD/check.py:/tmp/check.py:ro -e HOME=/tmp plane-mcp-club python /tmp/check.py "$SEED" $1; }
chk main
docker exec mcptest-db psql -U t -d t -qc "update workspace_members set is_active=false where member_id=(select id from users where email like 'removed@%'); update project_members set is_active=false where member_id=(select id from users where email like 'removed@%');"
chk cached; sleep 62; chk removed
echo "== key leak check in MCP logs (want 0)"; docker logs mcptest-mcp 2>&1 | grep -c plane_api_
echo "== payload leak (want 0)"; docker logs mcptest-mcp 2>&1 | grep -c "Test task"
docker logs mcptest-mcp 2>&1 | tail -4
