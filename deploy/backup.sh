#!/bin/bash
# =====================================================================
# NexaKnow nightly backup
# কাজ: database + documents ফোল্ডার → একটা গাঁটরি → S3 (nightly/)
# কে চালায়: cron, প্রতি রাতে 16:00 UTC (সিডনির রাত ২-৩টা)
# লগ: /var/log/nexaknow-backup.log
# =====================================================================

set -Eeuo pipefail
# -e : কোনো লাইন ব্যর্থ হলে সাথে সাথে থামো
# -u : অজানা variable ব্যবহার করলে error
# -o pipefail : "a | b"-তে a ব্যর্থ হলেও ধরো
# -E : function-এর ভেতরের ব্যর্থতাতেও on_fail চালাও


# ---------------------------------------------------------------------
# constants (একবার ঠিক, পরে বদলানো যাবে না)
# ---------------------------------------------------------------------

BUCKET="nexaknow-backups-663505294237"                            # S3 bucket
TOPIC="arn:aws:sns:ap-southeast-2:663505294237:nexaknow-alerts"  # email পাঠানোর SNS
REGION="ap-southeast-2"                                           # সিডনি

DAY=$(date -u +%Y-%m-%d)                      # আজকের তারিখ, যেমন 2026-10-22
WORK=$(mktemp -d /tmp/nexaknow-backup.XXXXXX) # অস্থায়ী খালি ফোল্ডার (কাজের টেবিল)
BUNDLE="/tmp/nexaknow-$DAY.tar.gz"            # শেষ গাঁটরি

readonly BUCKET TOPIC REGION DAY WORK BUNDLE


# ---------------------------------------------------------------------
# helper functions
# ---------------------------------------------------------------------

# log: সময়সহ একটা লাইন লেখো, যেমন  log "backup OK"
log() {
  local now
  now=$(date -u +%FT%TZ)
  echo "$now $*"
}

# on_fail: কিছু ব্যর্থ হলে email পাঠাও (bash নিজে ডাকে, trap ERR)
on_fail() {
  aws sns publish \
    --region "$REGION" \
    --topic-arn "$TOPIC" \
    --subject "NexaKnow backup FAILED" \
    --message "See /var/log/nexaknow-backup.log on the EC2" \
    > /dev/null
}

# cleanup: EC2-এর অস্থায়ী কপি মুছে দাও (bash নিজে ডাকে, trap EXIT)
# আসল database, volume, S3 ছোঁয় না
cleanup() {
  rm -rf "$WORK"
  rm -f  "$BUNDLE"
}

trap on_fail ERR      # কোনো লাইন ব্যর্থ  → on_fail
trap cleanup EXIT     # program শেষ       → cleanup


# ---------------------------------------------------------------------
# steps
# ---------------------------------------------------------------------

# ১. database → WORK/database.dump
dump_db() {
  docker exec nexaknow-postgres-1 \
    pg_dump -U nexaknow -d nexaknow --format=custom \
    > "$WORK/database.dump"
}

# ২. documents volume → WORK/documents.tar
#    ছোট busybox container: volume শুধু-পড়া (:ro), tar করে, মরে যায় (--rm)।
#    backend বন্ধ থাকলেও কাজ করে।
pack_documents() {
  docker run --rm \
    -v nexaknow_documents:/src:ro \
    busybox:1.36 \
    tar -C /src -cf - . \
    > "$WORK/documents.tar"
}

# ৩. দুটো ফাইল → একটা গাঁটরি
bundle() {
  tar -C "$WORK" -czf "$BUNDLE" database.dump documents.tar
}

# ৪. গাঁটরি → S3/nightly/  (অনুমতি EC2 role থেকে, key লাগে না)
upload() {
  aws s3 cp "$BUNDLE" "s3://$BUCKET/nightly/" --region "$REGION"
}


# ---------------------------------------------------------------------
# main
# ---------------------------------------------------------------------
main() {
  dump_db           # ১. আগে database (পরে ফাইল নিলে ভাঙা লিংক হয় না)
  pack_documents    # ২. তারপর ফাইল
  bundle            # ৩. দুটো এক গাঁটরিতে
  upload            # ৪. S3-তে
  log "backup OK"   # ৫. সব ঠিক
}

main "$@"
