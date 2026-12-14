# Install a Suitemod application with Compose

Run the installer on Linux or macOS in the directory containing `compose.yaml`
and the host's `docker/install.json`. Use Docker Engine 28 or newer, Compose
2.26 or newer, and Python 3.10 or newer. The installer prepares a private `.env`,
runs the host's setup commands in Compose, and waits for the application to
become healthy. Enter the application administrator credentials when prompted.

```sh
python3 docker/install.py
```

For source builds, build the host images first. From the runtime checkout,
run `python3 deploy/install.py --directory /path/to/application`. Use a trusted
bundle and review its setup commands before installing. The installer runs
each command in order and managed HTTPS also changes the host's Nginx configuration.

## Application bundle layout

- `compose.yaml` defines the `app` and `web` services. Set `APP_URL` in the app
  environment. Keep PHP-FPM on the Compose network without published ports.
  Publish exactly one web port with `127.0.0.1:${HTTP_PORT}:80`.
  Define a web health check so Compose waits for the application to respond.
- `docker/example.env` supplies defaults as plain `KEY=value` lines, including
  `COMPOSE_PROJECT_NAME`, `HTTP_PORT`, `APP_URL` and any matching image references.
  The installer generates `APP_KEY`, `DB_PASSWORD` and `POSTGRES_ADMIN_PASSWORD`.
- `docker/install.json` lists the arguments for each Compose command as an array
  of strings. Use commands that can safely run again after an interruption.
- `docker/install.py` and `docker/configure_https.py` come from this directory
  and must stay together.

Keep the generated `.env` private and back it up with the persistent data.
If it is lost, restore the original before retrying an existing installation.
The installer gives saved settings precedence over matching shell variables.
For manual Compose commands, unset conflicting variables in your shell first.

## Installation options

Use `--project-name` and `--port` to choose a new Compose project and loopback
port for another installation. `--url https://school.example.org` sets the public
origin when you configure an existing proxy yourself. The proxy forwards to the
chosen loopback port, preserves the hostname, and sets `X-Forwarded-Proto` to
the actual scheme.

## Manual Compose installation

From a fresh project directory, use OpenSSL to create a private `.env` from
the matching image pair in `docker/example.env`.

```sh
(
  umask 077
  set -eC
  app_key=$(openssl rand -base64 32)
  db_password=$(openssl rand -hex 32)
  postgres_admin_password=$(openssl rand -hex 32)
  {
    sed '/^APP_KEY=/d; /^DB_PASSWORD=/d; /^POSTGRES_ADMIN_PASSWORD=/d' docker/example.env
    printf 'APP_KEY=base64:%s\n' "$app_key"
    printf 'DB_PASSWORD=%s\n' "$db_password"
    printf 'POSTGRES_ADMIN_PASSWORD=%s\n' "$postgres_admin_password"
  } > .env
)
```

Set `APP_URL` and `HTTP_PORT` in `.env` as needed. For each array in
`docker/install.json`, pass those arguments to `docker compose` in order.
Then run `docker compose up -d --wait`.

## Managed HTTPS

On a Debian or Ubuntu systemd host with local Docker, use one public Nginx
service and the distribution's `nginx` and `certbot` packages. Install those prerequisites
before using the HTTPS option. Nginx must be running and include
`/etc/nginx/conf.d/*.conf`. Point the domain's DNS at the server and make its
public Nginx ports 80 and 443 reachable. Certbot uses the HTTP-01 challenge on
port 80. [Let's Encrypt challenge types](https://letsencrypt.org/docs/challenge-types/#http-01-challenge)

```sh
python3 docker/install.py --domain school.example.org --email admin@example.org
```

Passing `--domain` requests a Let's Encrypt certificate and accepts the
[Let's Encrypt terms](https://letsencrypt.org/repository/). Choose a separate
hostname per application. The installer sets `APP_URL` to the HTTPS origin,
starts the Compose project, then uses administrative privileges to configure
that hostname on the public Nginx service. Each application keeps its own
loopback port. Nginx serves the ACME challenge and redirects other HTTP traffic
to HTTPS. After issuance, the installer checks `https://<domain>/up` using the
system's trusted certificate authorities.

Certbot uses its packaged `certbot.timer` for renewal and reloads Nginx after
renewing the certificate. The installer starts the timer and runs a renewal dry
run. Operators can check future renewals using `systemctl status certbot.timer`
and `sudo certbot renew --dry-run` on the proxy host.
[Certbot automated renewals](https://eff-certbot.readthedocs.io/en/stable/using.html#automated-renewals)

For a retry, run the same command against the existing `.env`. The installer
keeps the original application key, database passwords and Compose project.
When adding HTTPS to an existing installation, first set `APP_URL` in `.env`
to the requested HTTPS origin. If another proxy already owns the hostname,
configure HTTPS there and use the public URL in `.env`.
