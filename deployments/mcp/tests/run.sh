#!/usr/bin/env bash
# Checks who the MCP server lets in, against a throwaway Plane with an empty
# database on an internal network. Needs the plane-api and plane-mcp-club images.
set -u
cd "$(dirname "$0")" || exit 1
failed=0
names="mcptest-mcp mcptest-api mcptest-db mcptest-redis mcptest-mq"
clean() { docker rm -fv $names >/dev/null 2>&1; docker network rm mcptest >/dev/null 2>&1; }
trap clean EXIT
clean

run() { docker run -d --network mcptest "$@" >/dev/null || exit 1; }
docker network create --internal mcptest >/dev/null || exit 1
run --name mcptest-db -e POSTGRES_PASSWORD=t -e POSTGRES_USER=t -e POSTGRES_DB=t postgres:15.7-alpine
run --name mcptest-redis valkey/valkey:7.2.11-alpine
run --name mcptest-mq -e RABBITMQ_DEFAULT_USER=t -e RABBITMQ_DEFAULT_PASS=t -e RABBITMQ_DEFAULT_VHOST=t \
  rabbitmq:3.13.6-management-alpine
run --name mcptest-api --network-alias api -v "$PWD/seed.py:/tmp/seed.py:ro" \
  -e DATABASE_URL=postgresql://t:t@mcptest-db:5432/t -e REDIS_URL=redis://mcptest-redis:6379/ \
  -e SECRET_KEY=test-only-secret-key-not-used-anywhere-else -e WEB_URL=http://localhost -e DEBUG=0 \
  -e RABBITMQ_HOST=mcptest-mq -e RABBITMQ_PORT=5672 -e RABBITMQ_USER=t -e RABBITMQ_PASSWORD=t -e RABBITMQ_VHOST=t \
  -e API_KEY_RATE_LIMIT=1000/minute --entrypoint sh plane-api -c \
  'python manage.py wait_for_db && python manage.py migrate --noinput >/dev/null \
   && python manage.py shell < /tmp/seed.py \
   && exec gunicorn -w 2 -k uvicorn.workers.UvicornWorker plane.asgi:application --bind 0.0.0.0:8000'
run --name mcptest-mcp --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m --cap-drop ALL \
  --security-opt no-new-privileges:true -e HOME=/tmp \
  -e PLANE_INTERNAL_BASE_URL=http://api:8000 -e ALLOWED_WORKSPACES=dronolab,dronolab-admin plane-mcp-club

for _ in $(seq 120); do
  docker logs mcptest-api 2>&1 | grep -q "Application startup complete" && break
  sleep 3
done
seed=$(docker logs mcptest-api 2>&1 | sed -n 's/^.*SEED{/{/p' | head -1)
[ -n "$seed" ] || { echo "FAIL: the test Plane did not start"; docker logs mcptest-api 2>&1 | tail -30; exit 1; }

check() {
  docker run --rm --network mcptest -v "$PWD/check.py:/tmp/check.py:ro" -e HOME=/tmp plane-mcp-club \
    python /tmp/check.py "$seed" "$1" || failed=1
}
check main
member="member_id = (select id from users where email like 'removed@%')"
docker exec mcptest-db psql -U t -d t -v ON_ERROR_STOP=1 -qc \
  "update workspace_members set is_active = false where $member; update project_members set is_active = false where $member" \
  || failed=1
check cached
sleep 62
check removed

logs=$(docker logs mcptest-mcp 2>&1)
if ! grep -q '"tool": "workitem"' <<<"$logs"; then echo "FAIL no tool calls in the log"; failed=1; fi
for text in plane_api_ "Test task" LEAKMARK; do
  if grep -q "$text" <<<"$logs"; then echo "FAIL log contains: $text"; failed=1; else echo "PASS log does not contain: $text"; fi
done
[ "$failed" = 0 ] && echo "ALL PASSED" || { echo "SOME CHECKS FAILED"; tail -20 <<<"$logs"; }
exit "$failed"
