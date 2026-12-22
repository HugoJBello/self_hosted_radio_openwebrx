#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
exec 9>"$project_dir/.radio-switch.lock"
flock -n 9 || { echo "Otra operación del receptor está en curso" >&2; exit 1; }
case "${1:-status}" in
  start)
    python3 "$project_dir/scripts/bootstrap.py"
    docker compose -f "$project_dir/docker-compose.yml" config --quiet
    docker compose -f "$project_dir/docker-compose.yml" up -d --wait --wait-timeout 180
    ;;
  restart)
    python3 "$project_dir/scripts/bootstrap.py"
    docker compose -f "$project_dir/docker-compose.yml" config --quiet
    docker compose -f "$project_dir/docker-compose.yml" up -d --force-recreate --wait --wait-timeout 180
    ;;
  stop) docker compose -f "$project_dir/docker-compose.yml" stop ;;
  status) docker compose -f "$project_dir/docker-compose.yml" ps -a ;;
  *) echo "Uso: $0 {start|restart|stop|status}" >&2; exit 2 ;;
esac
