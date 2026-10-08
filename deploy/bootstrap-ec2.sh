#!/bin/bash
# NexaKnow EC2 bootstrap (নতুন EC2 তৈরি করার script)
# How to use: paste this whole file into "User data" when launching a new EC2 (Ubuntu 24.04).
# (ব্যবহার: নতুন EC2 বানানোর সময় "User data" ঘরে পুরোটা paste করো)
# It runs once, as root, on the first boot. Log: /var/log/cloud-init-output.log
# (প্রথমবার চালু হলে নিজে একবার চলে। ফলাফল দেখতে ওই log ফাইল)

# Stop at the first error, so we never continue half-broken
# (কোনো লাইন fail করলে সাথে সাথে থামো, ভুল অবস্থায় এগোবে না)
set -euo pipefail

# ---------- Step 1: Docker (container চালানোর যন্ত্র) ----------

# Refresh Ubuntu's list of available packages (দোকানের তালিকা নতুন করো)
apt-get update

# Small tools we need below: downloader (curl), unzipper (unzip), certificates
# (নিচের কাজের জন্য ছোট যন্ত্র: download, unzip, নিরাপদ সংযোগ)
apt-get install -y ca-certificates curl unzip

# Folder for trusted signing keys (বিশ্বস্ত চাবি রাখার folder)
install -m 0755 -d /etc/apt/keyrings

# Download Docker's official key, so Ubuntu can check Docker is genuine
# (Docker-এর আসল চাবি আনো, যাতে নকল package ঢুকতে না পারে)
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

# Find this Ubuntu's code name, e.g. "noble" for 24.04 (Ubuntu-র ডাকনাম বের করো)
# shellcheck source=/dev/null
CODENAME="$(. /etc/os-release && echo "$VERSION_CODENAME")"

# Tell Ubuntu where Docker's packages live (Ubuntu-কে Docker-এর দোকানের ঠিকানা দাও)
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${CODENAME} stable" \
  > /etc/apt/sources.list.d/docker.list

# Refresh the list again, now including Docker's packages (নতুন দোকানসহ তালিকা আবার পড়ো)
apt-get update

# Install Docker and the compose plugin (Docker আর compose install করো)
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Start Docker now, and on every reboot (Docker এখনই চালু, আর প্রতিবার boot-এও)
systemctl enable --now docker

# ---------- Step 2: AWS CLI (সিন্দুক আর গুদামে ঢোকার যন্ত্র) ----------
# start.sh uses it to read secrets from Parameter Store and log in to ECR
# (start.sh এটা দিয়েই password আনে আর ECR-এ login করে)

# Download the installer (installer download করো)
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscliv2.zip

# Unzip it (zip খোলো)
unzip -q -o /tmp/awscliv2.zip -d /tmp

# Install it, or update if already there (install করো, আগে থাকলে নতুন করো)
/tmp/aws/install --update

# ---------- Step 3: 2 GB swap (RAM ফুরালে বাড়তি জায়গা) ----------
# Only if it doesn't exist yet, so running twice causes no error
# (শুধু আগে না থাকলে, যাতে দুবার চললেও error না হয়)
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile                           # make an empty 2 GB file (২ GB খালি ফাইল বানাও)
  chmod 600 /swapfile                                 # only root may read it (শুধু root পড়তে পারবে)
  mkswap /swapfile                                    # turn it into swap (swap হিসেবে তৈরি করো)
  swapon /swapfile                                    # switch swap on (swap চালু করো)
  echo '/swapfile none swap sw 0 0' >> /etc/fstab     # keep it on after reboot (restart-এর পরেও চালু থাকবে)
fi

# ---------- Step 4: empty folder for the app files (deploy-এর ফাইল রাখার ঘর) ----------
# The "Deploy prod" workflow fills this folder from S3 later
# (পরে Deploy prod এই folder-এ ফাইল এনে রাখবে)
mkdir -p /opt/nexaknow/deploy

# Done marker, visible in the log (শেষ হওয়ার চিহ্ন, log-এ দেখা যাবে)
echo "NexaKnow bootstrap finished"
