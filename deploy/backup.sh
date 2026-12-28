#!/usr/bin/env bash
# Save the database (products, photos, orders) and keep the last 14 days.
# These files are on the same server, so also turn on Lightsail automatic snapshots.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
DIR=$(cd ../.. && pwd)/backups
mkdir -p "$DIR"
FILE="$DIR/midcenturist-$(date +%F-%H%M).dump"
sudo docker compose exec -T db pg_dump -U midcenturist -Fc midcenturist > "$FILE.part"
mv "$FILE.part" "$FILE"
find "$DIR" -name 'midcenturist-*' -mtime +14 -delete
echo "$(date '+%F %T') saved $FILE"
