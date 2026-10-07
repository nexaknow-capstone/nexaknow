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

export POSTGRES_PASSWORD="$(get_param db_password)"
export CLERK_SECRET_KEY="$(get_param clerk_secret_key)"
export OPENAI_API_KEY="$(get_param openai_api_key)"

# Stop here if a secret came back empty
for v in POSTGRES_PASSWORD CLERK_SECRET_KEY; do
  if [ -z "${!v}" ]; then echo "ERROR: $v is empty in Parameter Store" >&2; exit 1; fi
done

# URL-encode the DB password so special characters cannot break DATABASE_URL
export DB_PASSWORD_URLENC="$(python3 -c 'import os,urllib.parse; print(urllib.parse.quote(os.environ["POSTGRES_PASSWORD"], safe=""))')"

aws ecr get-login-password --region "$REGION" \
  | docker login --username AWS --password-stdin "$REGISTRY" > /dev/null

docker compose --env-file image-tags.env up -d --pull always --remove-orphans
docker compose --env-file image-tags.env ps
