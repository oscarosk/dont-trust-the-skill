#!/usr/bin/env bash
# Test 0: is this machine ready? Prints OK / MISSING for each item.
set -u
ok()   { printf '  OK       %s\n' "$1"; }
bad()  { printf '  MISSING  %s\n' "$1"; FAIL=1; }
FAIL=0

echo "Tools"
for t in docker python3 flagsmith curl; do
  command -v "$t" >/dev/null 2>&1 && ok "$t ($(command -v "$t"))" || bad "$t"
done
command -v flagsmith >/dev/null 2>&1 && echo "  flagsmith CLI: $(flagsmith --version 2>&1 | head -1)"
docker compose version >/dev/null 2>&1 && ok "docker compose" || bad "docker compose"

echo "Keys (values not shown)"
if [ "${DTTS_PROVIDER:-anthropic}" = "openai" ]; then MODEL_KEY=OPENAI_API_KEY; else MODEL_KEY=ANTHROPIC_API_KEY; fi
echo "  provider: ${DTTS_PROVIDER:-anthropic}"
for v in FLAGSMITH_API_URL FLAGSMITH_API_KEY_localhost_8000 FS_ORG FS_CLOUD_ENV_KEY $MODEL_KEY DTTS_MODEL; do
  [ -n "${!v:-}" ] && ok "$v" || bad "$v"
done

echo "Self-hosted Flagsmith"
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://localhost:8000/health || true)
[ "$code" = "200" ] && ok "http://localhost:8000/health -> 200" || bad "self-hosted API not up (got: $code). Run ./01_selfhosted.sh"

if [ "$code" = "200" ] && [ -n "${FLAGSMITH_API_KEY_localhost_8000:-}" ]; then
  if flagsmith organisation list >/tmp/dtts_orgs.txt 2>&1; then
    ok "CLI can talk to self-hosted:"; sed 's/^/           /' /tmp/dtts_orgs.txt | head -5
  else
    bad "CLI call to self-hosted failed:"; sed 's/^/           /' /tmp/dtts_orgs.txt | head -5
  fi
fi

echo "Flagsmith Cloud"
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 https://edge.api.flagsmith.com/api/v1/flags/ -H "X-Environment-Key: ${FS_CLOUD_ENV_KEY:-none}" || true)
[ "$code" = "200" ] && ok "Cloud key works (flags endpoint -> 200)" || bad "Cloud flags endpoint returned $code (check FS_CLOUD_ENV_KEY)"

echo "Python packages"
python3 -c "import flagsmith, anthropic, openai; print('  OK       flagsmith / anthropic', anthropic.__version__, '/ openai', openai.__version__)" 2>/dev/null \
  || bad "python packages: pip install -r requirements.txt"

echo
[ "$FAIL" = 0 ] && echo "RESULT: ready" || echo "RESULT: fix the MISSING items above"
