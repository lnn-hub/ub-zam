#!/usr/bin/env bash
# УБ Зам-ыг компьютер дээрээ асаана: Docker → Valhalla → backend.
#   ./dev.sh          жинхэнэ өгөгдлийн сантай
#   ./dev.sh demo     туршилтын түгжрэлийн өгөгдөлтэй (🚦 давхаргыг харахад)
# Зогсоох: Ctrl+C (Valhalla Docker дээр үргэлжлэн ажиллана: docker compose stop)
set -euo pipefail
cd "$(dirname "$0")"

if ! docker info >/dev/null 2>&1; then
  echo "Docker асааж байна…"
  open -a Docker
  until docker info >/dev/null 2>&1; do sleep 2; done
fi
docker compose up -d
echo "Valhalla бэлэн болохыг хүлээж байна…"
until curl -s localhost:8002/status >/dev/null; do sleep 2; done

cd backend
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
if [ "${1:-}" = "demo" ]; then
  export UBZAM_PROBES_DB=data/demo.sqlite3
  [ -f "$UBZAM_PROBES_DB" ] || .venv/bin/python -m tools.seed_demo_traffic
  echo "⚠ Туршилтын өгөгдлийн сан: $UBZAM_PROBES_DB"
fi

IP=$(ipconfig getifaddr en0 || echo localhost)
cat <<EOF

✅ Бэлэн
   Backend:  http://$IP:8000/docs
   iPhone-д суулгах (утас кабелиар холбоотой, ижил сүлжээнд):
     cd app && flutter build ios --release --dart-define=BACKEND_URL=http://$IP:8000 && flutter install --release

EOF
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
