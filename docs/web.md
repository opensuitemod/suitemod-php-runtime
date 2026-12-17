# Build a web application

Use the [development prerequisites](index.md). Build the two bases from the same Runtime checkout.

```sh
docker build --target fpm -t suitemod-php-runtime:fpm .
docker build --target web -t suitemod-php-runtime:web .
```

In your application's Dockerfile, extend the bases using a prepared build
context containing your application, production dependencies and built assets.
Exclude secrets, local environment files and private data from that context.

```dockerfile
FROM suitemod-php-runtime:fpm AS app
COPY . /var/www/html/
USER root
RUN mkdir -p storage/app/public bootstrap/cache \
    && chown -R www-data:www-data storage bootstrap/cache
USER www-data

FROM suitemod-php-runtime:web AS web
COPY --from=app /var/www/html/public/ /var/www/html/public/
```

The production containers start as `www-data` (UID 33) and `nginx`.
Keep application code and public assets owned by root. Generate assets and
install dependencies at build time. Make sure existing storage volumes allow
writes by UID 33. Both services support `cap_drop: [ALL]` and
`security_opt: ["no-new-privileges:true"]` on Docker Engine.

Build both targets. Run them as Compose services named `app` and `web` on a
shared network. Keep FastCGI internal. Publish only the web port on loopback,
for example `127.0.0.1:8080:80`. In production, configure the public proxy
to overwrite `X-Forwarded-Proto` with the actual request scheme.

- Mount only public uploads at `/srv/suitemod-public-storage` in `web`, read-only.
  Nginx serves that directory under `/storage/` and blocks symlinks there.
- The PHP image accepts individual uploads up to 5 MiB. The Nginx and PHP
  request limits are 8 MiB total, including form fields and multipart overhead.
  If you raise the limits, check the application and public proxy as well.
- PHP-FPM starts workers on demand. Set `PHP_FPM_MAX_CHILDREN` on `app` to
  adjust the default limit of six. Size it against measured memory use.
- Set `PHP_OPCACHE_VALIDATE_TIMESTAMPS=1` when mounting editable PHP sources.
  Production images default to `0` and should be replaced on code changes.

Application bundles own database setup, persistent storage, migrations and
administrator creation. See `deploy/README.md` in the runtime checkout
for the bundle layout, retry behavior and certificate renewal.

## Verify the pair

From the application directory, run `docker compose ps` and check that
the web health check passes. If Nginx serves static assets but dynamic
requests fail, inspect `docker compose logs web app`. Confirm that both
images came from the same build and the internal service is named `app`.
Keep port 9000 internal while troubleshooting.
