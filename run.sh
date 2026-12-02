#!/bin/zsh
# Khởi động dashboard: ./run.sh  → mở http://localhost:8765
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; }
[ -f .env ] || cp .env.example .env
echo "Ink Mountain Studio → http://localhost:8765"
exec .venv/bin/uvicorn dashboard.app:app --host 127.0.0.1 --port 8765
