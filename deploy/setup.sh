#!/usr/bin/env bash
# First-time setup on a new Ubuntu server. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"
DEPLOY=$PWD
ROOT=$(cd ../.. && pwd)

if ! swapon --show | grep -q /swapfile; then
  echo "Adding 4 GB of swap (the builds need it on a small server)"
  [ -f /swapfile ] || { sudo fallocate -l 4G /swapfile; sudo chmod 600 /swapfile; sudo mkswap /swapfile; }
  sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

if ! command -v docker >/dev/null; then
  echo "Installing Docker"
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io docker-compose-v2 docker-buildx
fi

for repo in midcenturist-crm-demo midcenturist-official; do
  [ -d "$ROOT/$repo" ] || git clone "https://github.com/nostalgic-code/$repo.git" "$ROOT/$repo"
done

if [ ! -f .env ]; then
  read -rp "CMS login email: " email
  while :; do
    read -rsp "CMS login password (at least 12 characters, no single quotes): " pass; echo
    read -rsp "Same password again: " again; echo
    if [ "$pass" != "$again" ]; then echo "They don't match, try again."
    elif [ ${#pass} -lt 12 ] || [[ "$pass" == *"'"* ]]; then echo "Too short, or has a single quote."
    else break; fi
  done
  umask 077
  while IFS= read -r line; do
    case "$line" in
      POSTGRES_PASSWORD=|SECRET_KEY=|ADMIN_JWT_SECRET=|NEXTAUTH_SECRET=) printf "%s'%s'\n" "$line" "$(openssl rand -hex 32)" ;;
      ADMIN_EMAIL=) printf "%s'%s'\n" "$line" "$email" ;;
      ADMIN_PASSWORD=) printf "%s'%s'\n" "$line" "$pass" ;;
      *) printf '%s\n' "$line" ;;
    esac
  done < env.example > .env.new
  mv .env.new .env
  echo "Settings saved in $DEPLOY/.env"
fi

# Database backup every night at 02:15 server time
( crontab -l 2>/dev/null | grep -v midcenturist-backup || true
  echo "15 2 * * * bash $DEPLOY/backup.sh >> $ROOT/backup.log 2>&1 # midcenturist-backup" ) | crontab -

bash "$DEPLOY/deploy.sh"
