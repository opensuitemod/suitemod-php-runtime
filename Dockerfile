FROM composer/composer:2.11.4-bin@sha256:d3e0428ae2845c9a97ffc106720a3eacd8316729f976b760b29c226a84fce6af AS composer

FROM php:8.6.0-cli-trixie@sha256:9bc69093cdff73d2dcf12bc34f4c308b8496a27dc3e6a4d0c332877289c6bf13 AS development
RUN --mount=type=bind,source=install-extensions.sh,target=/tmp/install-extensions.sh \
    sh /tmp/install-extensions.sh git libonig-dev unzip zip \
    && docker-php-ext-install -j4 mbstring
COPY --from=composer /composer /usr/local/bin/composer
COPY LICENSE /usr/local/share/licenses/suitemod-php-runtime/LICENSE
COPY licenses/docker-library-php.txt /usr/local/share/licenses/docker-library-php/LICENSE
LABEL org.opencontainers.image.title="Suitemod PHP development" \
      org.opencontainers.image.source="https://github.com/opensuitemod/suitemod-php-runtime" \
      org.opencontainers.image.licenses="MIT"

FROM php:8.6.0-fpm-trixie@sha256:df9ead21fc3a43c80587a5461db3b859b0f6e3effe5da33a22fc762d5d8a4364 AS fpm-extensions
RUN --mount=type=bind,source=install-extensions.sh,target=/tmp/install-extensions.sh \
    sh /tmp/install-extensions.sh libonig-dev \
    && docker-php-ext-install -j4 mbstring

# Keep the official PHP binaries and their matching Debian ABI, without the toolchain.
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS fpm
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        ca-certificates libargon2-1 libcurl4t64 libfreetype6 libicu76 libjpeg62-turbo \
        libonig5 libpng16-16t64 libpq5 libreadline8t64 libsodium23 libsqlite3-0 \
        libssl3t64 libxml2 libzip5 tzdata \
    && rm -rf /var/lib/apt/lists/*
ENV PHP_INI_DIR=/usr/local/etc/php PHP_FPM_MAX_CHILDREN=6 PHP_OPCACHE_VALIDATE_TIMESTAMPS=0
COPY --from=fpm-extensions /usr/local/bin/php /usr/local/bin/docker-php-entrypoint /usr/local/bin/
COPY --from=fpm-extensions /usr/local/sbin/php-fpm /usr/local/sbin/
COPY --from=fpm-extensions /usr/local/lib/php/extensions/ /usr/local/lib/php/extensions/
COPY --from=fpm-extensions /usr/local/etc/ /usr/local/etc/
COPY --from=fpm-extensions /usr/local/share/licenses/php/ /usr/local/share/licenses/php/
COPY fpm.conf /usr/local/etc/php-fpm.d/zz-suitemod.conf
COPY runtime.ini /usr/local/etc/php/conf.d/zz-suitemod-runtime.ini
COPY LICENSE /usr/local/share/licenses/suitemod-php-runtime/LICENSE
COPY licenses/docker-library-php.txt /usr/local/share/licenses/docker-library-php/LICENSE
RUN cp "$PHP_INI_DIR/php.ini-production" "$PHP_INI_DIR/php.ini"
LABEL org.opencontainers.image.title="Suitemod PHP-FPM" \
      org.opencontainers.image.source="https://github.com/opensuitemod/suitemod-php-runtime" \
      org.opencontainers.image.licenses="MIT"
WORKDIR /var/www/html
USER www-data
EXPOSE 9000
STOPSIGNAL SIGQUIT
ENTRYPOINT ["docker-php-entrypoint"]
CMD ["php-fpm"]

FROM nginx:1.30.9-alpine3.24@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce AS web
# Keep port 80 on the Docker network. Only the PID and cache need writable paths.
RUN apk upgrade --no-cache \
    && sed -i '/^user /d; s|/run/nginx.pid|/tmp/nginx.pid|' /etc/nginx/nginx.conf \
    && chown nginx:nginx /var/cache/nginx
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY LICENSE /usr/local/share/licenses/suitemod-php-runtime/LICENSE
COPY licenses/nginx-docker-nginx.txt /usr/local/share/licenses/nginx-docker-nginx/LICENSE
LABEL org.opencontainers.image.title="Suitemod Nginx" \
      org.opencontainers.image.source="https://github.com/opensuitemod/suitemod-php-runtime" \
      org.opencontainers.image.licenses="MIT"
USER nginx
