# Develop with Suitemod PHP Runtime

Use the CLI image to run Composer and PHP without installing them on the host.
The development image includes PHP 8.6, Composer, PostgreSQL PDO, PCNTL,
BCMath, Intl, GD, ZIP, Git and unzip. For HTTP traffic see
[Build a web application](web.md).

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

The optional package development services in `compose.packages.yaml` mount
sibling checkouts for contributors working across Suitemod packages. Only
use a service if you have the checkouts listed in its volumes. The services
build the development target from this checkout. You can build and verify
all three runtime images without those packages.

Check that `php -v` reports PHP 8.6 and Composer reports its version.
If a sibling checkout is missing, use the standalone image command above
or provide the mounts required by the selected service.
