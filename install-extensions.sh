#!/bin/sh
set -eu

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends
apt-get install -y --no-install-recommends \
    libfreetype-dev libicu-dev libjpeg-dev libpng-dev libpq-dev libzip-dev "$@"
docker-php-ext-configure gd --with-jpeg --with-freetype
docker-php-ext-install -j4 bcmath gd intl pcntl pdo_pgsql zip
rm -rf /var/lib/apt/lists/*
