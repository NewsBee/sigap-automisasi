#!/usr/bin/env bash
# Jalankan dari host Linux sesudah menghentikan app. Biarkan db aktif.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
services="$(docker compose ps --status running --services)"
if grep -qx app <<<"$services" || ! grep -qx db <<<"$services"; then
  echo 'Hentikan app dan pastikan db berjalan sebelum mencadangkan.' >&2
  exit 1
fi
archive="$(
  docker compose exec -T db sh -ec '
    MYSQL_PWD="$(cat /run/secrets/mysql_app)"
    export MYSQL_PWD
    exec mysqldump --no-defaults --single-transaction --no-tablespaces \
      --set-gtid-purged=OFF --skip-triggers --column-statistics=0 --skip-lock-tables \
      --default-character-set=utf8mb4 --protocol=TCP --host=127.0.0.1 --user=bii_app bii_dokumen
  ' | docker compose run --rm --no-deps -T app python cadangkan.py --stdin
)"
if ! [[ "$archive" =~ ^/data/cadangan/BII-[0-9]{8}-[0-9]{6}\.zip$ ]]; then
  echo 'Tidak menerima nama berkas cadangan yang sesuai.' >&2
  exit 1
fi
mkdir -p cadangan-server
target="cadangan-server/${archive##*/}"
temp="$(mktemp cadangan-server/.salinan-XXXXXXXX)"
trap 'rm -f -- "$temp"' EXIT
docker compose run --rm --no-deps -T app cat "$archive" > "$temp"
python3 - "$temp" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    if 'bii.sql' not in archive.namelist() or archive.testzip() is not None:
        sys.exit('Salinan ZIP tidak lengkap.')
PY
ln "$temp" "$target"
echo "Cadangan berhasil disalin ke $target. Jalankan kembali layanan app."
