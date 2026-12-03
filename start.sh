#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "Starting TS-Researcher (frontend + backend + MySQL + Milvus)..."
docker compose -f deploy/docker-compose.yml up -d --build

echo
echo "All services are starting. First run may take a few minutes to pull images."
echo "Open http://localhost once the containers are healthy."
echo "To stop: docker compose -f deploy/docker-compose.yml down"
