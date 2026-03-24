#!/bin/bash
# QuantForge backend services startup script
# Run from WSL: cd /mnt/c/QuantForge && bash start.sh
#
# This starts postgres, redis, backend API, and celery worker.
# Run the frontend separately on Windows in stable mode:
#   cd frontend && npm run build && npm run start

cd /mnt/c/QuantForge

echo "=== Starting QuantForge Backend Services ==="

docker compose up -d postgres redis
echo "Waiting for database and cache..."
sleep 10

docker compose up -d backend worker

sleep 5
docker compose ps

WSL_IP=$(ip addr show eth0 | grep 'inet ' | awk '{print $2}' | cut -d/ -f1)
echo ""
echo "=== Backend services running ==="
echo "  Backend API:  http://localhost:8000  (via port forwarding)"
echo "  API Docs:     http://localhost:8000/docs"
echo "  WSL2 IP:      $WSL_IP"
echo ""
echo "If port forwarding isn't set up, run this in admin PowerShell:"
echo "  netsh interface portproxy add v4tov4 listenport=8000 listenaddress=0.0.0.0 connectport=8000 connectaddress=$WSL_IP"
echo ""
echo "Then start the frontend on Windows:"
echo "  cd C:\\QuantForge\\frontend && npm run build && npm run start"
