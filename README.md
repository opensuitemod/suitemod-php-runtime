# Suitemod PHP Runtime

[![CI](https://github.com/opensuitemod/suitemod-php-runtime/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/opensuitemod/suitemod-php-runtime/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/opensuitemod/suitemod-php-runtime)](https://github.com/opensuitemod/suitemod-php-runtime/releases/latest)
[![License](https://img.shields.io/github/license/opensuitemod/suitemod-php-runtime)](LICENSE)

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

## Capabilities

- [Verify an image](RELEASING.md#verify-an-image) for Linux AMD64 or ARM64. Check the signature, provenance and software inventory, then pin its digest.
- [Serve a Laravel application](docs/web.md) with separate Nginx and PHP-FPM services. Run workers and migrations with the same PHP image.
- [Install an application bundle](deploy/README.md) with Compose. Generate secrets once, reuse them on retry and wait for a healthy application.
- [Configure multiple installations](deploy/README.md#installation-options) with separate project names and loopback ports.
- [Set up managed HTTPS](deploy/README.md#managed-https) on supported hosts with Nginx and Certbot, including a renewal test.

## Try the development image

[Run PHP and Composer](docs/index.md) in a container or use
[package services](compose.packages.yaml) for sibling development checkouts.

## Run a web application

- [Build matching PHP-FPM and Nginx images](docs/web.md) for an application.
- [Install an application with Compose](deploy/README.md) and configure optional HTTPS.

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
