# Suitemod PHP Runtime

Build a PHP development container or run a Laravel application behind Nginx.
This repository provides three Docker targets and a [Compose installer](deploy/README.md)
for applications that ship their own setup commands.

| Target | What it provides | What you supply |
| --- | --- | --- |
| `development` | PHP CLI, Composer, Git, ZIP and unzip | Your project and its dependencies |
| `fpm` | PHP-FPM and PHP CLI for requests, workers and migrations | Application code and installed dependencies at `/var/www/html` |
| `web` | Nginx on port 80 with FastCGI routing to `app:9000` | The matching application's `public/` directory |

Both PHP images include PHP 8.6, BCMath, GD with JPEG and FreeType, Intl,
mbstring, PCNTL, PostgreSQL PDO and ZIP. See the [Dockerfile](Dockerfile)
for exact base versions. The [release guide](RELEASING.md) explains version
support, published image names and how to verify a release by digest.

## Try the development image

Use Docker Engine 28 or newer with BuildKit and Linux containers. Run these
commands from the repository root. No application checkout is required.

```sh
docker build --target development -t suitemod-php-runtime:development .
docker run --rm suitemod-php-runtime:development php -v
docker run --rm suitemod-php-runtime:development composer --version
```

To run Composer in a PHP project, change into that project's directory and run
the following command as your own user on Linux.

```sh
docker run --rm --user "$(id -u):$(id -g)" -e COMPOSER_HOME=/tmp/composer \
  -v "$PWD:/workspace" -w /workspace suitemod-php-runtime:development composer install
```

The optional [package development services](compose.packages.yaml) mount
sibling checkouts for contributors working across Suitemod packages. Only
use a service if you have the checkouts listed in its volumes. You can build
and verify all three runtime images without those packages.

## Run a web application

Build the two bases from the same checkout.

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
administrator creation. See [installation and optional HTTPS](deploy/README.md)
for the bundle layout, retry behavior and certificate renewal.

## Verify a checkout

With Python 3.10+, Docker Compose 2.26+ and a local Docker daemon on Linux,
run the integration checks from the repository root.

```sh
python3 -B tests/verify.py
```

This runs installer tests, validates the package Compose file and builds all
three images. It checks that an installer retry preserves the application key,
submits a 5 MiB file, checks routes and storage, then verifies that Nginx
reconnects when PHP-FPM moves to a different IP address. It needs no
sibling repositories, public DNS, certificates or application credentials.
CI also runs `docker build --check .` and `shellcheck install-extensions.sh scripts/*.sh`.
For the installer unit tests alone, run `python3 -B -m unittest discover -s deploy`.

## Contribute and get help

Open an issue in this repository for runtime problems. Include the target,
versions, smallest reproducer and redacted output. Report possible vulnerabilities
[privately](https://github.com/opensuitemod/.github/blob/main/SECURITY.md).
See the [contribution guide](https://github.com/opensuitemod/.github/blob/main/CONTRIBUTING.md)
and [changelog](CHANGELOG.md).

## License

Original Suitemod code and configuration are [MIT licensed](LICENSE).
Base images and bundled third-party software retain their own licenses.

Each image includes the Suitemod license and the applicable upstream
container license under `/usr/local/share/licenses/`. The PHP images also
include PHP's redistribution notices in the `php/` subdirectory. Composer's
notices are inside its PHAR archive. Nginx package notices are under
`/usr/share/licenses/`.

The container scripts come from [Docker Library PHP](https://github.com/docker-library/php/blob/6c58a766fb7ecb61a99803a05f2a41998cef2c29/LICENSE)
and [NGINX Docker](https://github.com/nginx/docker-nginx/blob/0f97ccfcfb9b2c1947583e741d33ee2535953ffa/LICENSE).
