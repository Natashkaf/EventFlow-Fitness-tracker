set -euo pipefail

echo "[superset-entrypoint] db upgrade"
superset db upgrade

echo "[superset-entrypoint] ensure admin (${SUPERSET_ADMIN_USER:-admin})"
superset fab create-admin \
    --username "${SUPERSET_ADMIN_USER:-admin}" \
    --firstname Admin \
    --lastname User \
    --email "${SUPERSET_ADMIN_EMAIL:-admin@example.com}" \
    --password "${SUPERSET_ADMIN_PASSWORD:-admin}" \
    || echo "[superset-entrypoint] admin уже существует"

echo "[superset-entrypoint] init (разрешения)"
superset init

echo "[superset-entrypoint] запуск сервера"
exec /app/docker/entrypoints/run-server.sh "$@"
