#!/bin/bash
# Nightly database backup to S3 (রাতের database backup, S3-তে)
set -euo pipefail

BUCKET=nexaknow-backups-663505294237
TOPIC=arn:aws:sns:ap-southeast-2:663505294237:nexaknow-alerts
FILE="/tmp/nexaknow-$(date -u +%Y-%m-%d).dump"

# If any step fails, send an email (কোনো ধাপ fail করলে email)
trap 'aws sns publish --region ap-southeast-2 --topic-arn "$TOPIC" --subject "NexaKnow backup FAILED" --message "See /var/log/nexaknow-backup.log on the EC2"' ERR

# 1. Copy the database into a file (database-এর কপি একটা ফাইলে)
docker exec nexaknow-postgres-1 pg_dump -U nexaknow -d nexaknow --format=custom > "$FILE"

# 2. Upload it to S3 (S3-তে পাঠাও)
aws s3 cp "$FILE" "s3://$BUCKET/postgres/" --region ap-southeast-2

# 3. Delete the copy on the EC2 (EC2-র কপি মুছে দাও)
rm "$FILE"
echo "$(date -u) backup OK"
