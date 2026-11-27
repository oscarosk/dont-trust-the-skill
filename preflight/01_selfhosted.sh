#!/usr/bin/env bash
# Test 1: start self-hosted Flagsmith (the sandbox the agent works in).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p selfhosted && cd selfhosted
[ -f docker-compose.yml ] || curl -fsSL -o docker-compose.yml \
  https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml
docker compose up -d

printf 'Waiting for http://localhost:8000/health '
for _ in $(seq 1 90); do
  if [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/health || true)" = "200" ]; then
    echo " up."; break
  fi
  printf '.'; sleep 2
done

cat <<'EOF'

One-time manual steps (about 3 minutes):
  1. Open http://localhost:8000 and sign up (any email, local only).
  2. Create an organisation, e.g. "dtts". Put its name in FS_ORG.
  3. Organisation settings -> API Keys -> create one.
     Put it in FLAGSMITH_API_KEY_localhost_8000.
  4. Back in the preflight folder:  set -a; source .env; set +a
     then run ./00_check.sh again.
EOF
