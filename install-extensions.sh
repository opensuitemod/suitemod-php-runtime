#!/bin/sh
set -eu

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends
apt-get install -y --no-install-recommends \
    libfreetype-dev libicu-dev libjpeg-dev libpng-dev libpq-dev libzip-dev "$@"
docker-php-ext-configure gd --with-jpeg --with-freetype
docker-php-ext-install -j4 bcmath gd intl pcntl pdo_pgsql zip
rm -rf /var/lib/apt/lists/*

# Keep the notices from this PHP build, including the two source headers
# referenced by README.REDIST.BINS. The final FPM image omits the archive.
notices=/usr/local/share/licenses/php
mkdir -p "$notices"
tar -xJf /usr/src/php.tar.xz -C "$notices" --strip-components=1 --wildcards \
    '*/LICENSE*' '*/COPYING*' '*/NOTICE*' '*/README.REDIST.BINS' \
    '*/ext/hash/hash_sha_ni.c' '*/ext/hash/hash_sha_sse2.c'
for source in "$notices"/ext/hash/hash_sha_*.c; do
    sed -n '1,/^ \*\/$/p' "$source" > "$source.NOTICE"
    rm "$source"
done
