#!/usr/bin/env bash
# Get the latest code and restart. Run this for every update.
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(cd ../.. && pwd)
branch() { sed -nE "s/^$1=['\"]?([^'\"]+)['\"]?\$/\1/p" .env; }

update() {
  echo "Updating $1 ($2)"
  git -C "$ROOT/$1" fetch --quiet origin
  git -C "$ROOT/$1" switch --quiet "$2"
  git -C "$ROOT/$1" merge --quiet --ff-only "origin/$2"
}
update midcenturist-api "$(branch API_BRANCH)"
update midcenturist-crm-demo "$(branch CMS_BRANCH)"
update midcenturist-official "$(branch WEBSITE_BRANCH)"

# One at a time, so a small server doesn't run out of memory.
for app in api cms website; do sudo docker compose build "$app"; done
sudo docker compose up -d --remove-orphans
sudo docker compose restart caddy
sudo docker image prune -f >/dev/null
sudo docker compose ps
