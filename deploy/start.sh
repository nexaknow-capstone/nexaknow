#!/usr/bin/env bash
# Loads secrets from Parameter Store into memory (never to disk) and starts the stack.
# Usage: sudo ./start.sh
set -euo pipefail
cd "$(dirname "$0")"

REGION=ap-southeast-2
REGISTRY=663505294237.dkr.ecr.${REGION}.amazonaws.com

get_param() {
  aws ssm get-parameter --name "/nexaknow/pilot/$1" --with-decryption \
    --region "$REGION" --query Parameter.Value --output text
}

# Assign first, export after: if aws fails, set -e stops the script here
POSTGRES_PASSWORD="$(get_param db_password)"
CLERK_SECRET_KEY="$(get_param clerk_secret_key)"
OPENAI_API_KEY="$(get_param openai_api_key)"
GEMINI_API_KEY="$(get_param gemini_api_key 2>/dev/null || true)"
if [ -z "$GEMINI_API_KEY" ]; then echo "WARNING: gemini_api_key missing in Parameter Store; Copilot will not answer" >&2; fi
GRAFANA_ADMIN_PASSWORD="$(get_param grafana_admin_password)"
export POSTGRES_PASSWORD CLERK_SECRET_KEY OPENAI_API_KEY GEMINI_API_KEY GRAFANA_ADMIN_PASSWORD

# Stop here if a secret came back empty
for v in POSTGRES_PASSWORD CLERK_SECRET_KEY GRAFANA_ADMIN_PASSWORD; do
  if [ -z "${!v}" ]; then echo "ERROR: $v is empty in Parameter Store" >&2; exit 1; fi
done

# URL-encode the DB password so special characters cannot break DATABASE_URL
DB_PASSWORD_URLENC="$(python3 -c 'import os,urllib.parse; print(urllib.parse.quote(os.environ["POSTGRES_PASSWORD"], safe=""))')"
export DB_PASSWORD_URLENC

aws ecr get-login-password --region "$REGION" \
  | docker login --username AWS --password-stdin "$REGISTRY" > /dev/null

docker compose --env-file image-tags.env up -d --pull always --remove-orphans
docker compose --env-file image-tags.env ps

# Install the nightly backup schedule (backup-এর সময়সূচি বসাও)
install -m 0644 nexaknow-backup.cron /etc/cron.d/nexaknow-backup
