#!/usr/bin/env python3
"""Configure one Nginx site and its Let's Encrypt certificate on a systemd host."""
import argparse
import fcntl
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SITES = Path("/etc/nginx/conf.d")
CERTIFICATES = Path("/etc/letsencrypt/live")
WEBROOT = Path("/var/lib/suitemod-acme")
LOCK = Path("/run/suitemod-https.lock")


def domain_name(value):
    domain = value.removesuffix(".").lower()
    labels = domain.split(".")
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(domain) > 253 or len(labels) < 2 or labels[-1].isdigit() or not all(
        re.fullmatch(label, part) for part in labels
    ):
        raise argparse.ArgumentTypeError("Use a DNS hostname such as school.example.org.")
    return domain


def http_port(value):
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise argparse.ArgumentTypeError("Use a port from 1 to 65535.")
    return int(value)


def contact_email(value):
    if not re.fullmatch(r"[^\s@]+@[^\s@]+", value):
        raise argparse.ArgumentTypeError("Use a contact email address for Let's Encrypt.")
    return value


def site_owner(domain, port):
    return f"# Managed by Suitemod for {domain} at 127.0.0.1:{port}\n"


def site_config(domain, port, certificate=None):
    fallback = f"301 https://{domain}$request_uri" if certificate else "404"
    site = site_owner(domain, port) + f"""server {{
    listen 80;
    listen [::]:80;
    server_name {domain};

    if ($host != {domain}) {{ return 421; }}

    location ^~ /.well-known/acme-challenge/ {{
        root {WEBROOT};
        default_type text/plain;
        try_files $uri =404;
    }}

    location / {{
        return {fallback};
    }}
}}
"""
    if certificate:
        site += f"""
server {{
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name {domain};
    ssl_certificate {certificate}/fullchain.pem;
    ssl_certificate_key {certificate}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 8m;

    if ($host != {domain}) {{ return 421; }}

    location / {{
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Port $server_port;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header Forwarded "";
    }}
}}
"""
    return site


def write_site(path, content):
    if content is None:
        path.unlink(missing_ok=True)
        return
    # Stay on the same filesystem but outside Nginx's *.conf glob until complete.
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        staging = Path(directory) / "site"
        staging.write_text(content, encoding="utf-8")
        staging.chmod(0o644)
        staging.replace(path)


def reload_site(path, domain):
    result = subprocess.run(["nginx", "-T"], check=False, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"Nginx rejected its configuration. {result.stderr.strip()}")
    if path.exists() and f"# configuration file {path}:" not in result.stdout.splitlines():
        raise RuntimeError(f"Nginx must include {SITES}/*.conf.")
    if f'conflicting server name "{domain}"' in result.stderr:
        raise RuntimeError(f"Nginx already serves {domain}. Use the existing proxy configuration for this domain.")
    subprocess.run(["systemctl", "reload", "nginx"], check=True)


def configure(domain, email, port):
    if port in (80, 443):
        raise RuntimeError("Select a loopback application port other than 80 or 443.")
    subprocess.run(["systemctl", "is-active", "--quiet", "nginx"], check=True)
    subprocess.run(["systemctl", "cat", "certbot.timer"], stdout=subprocess.DEVNULL, check=True)
    # Keep long DNS names within filesystem limits and reuse the same lineage on retries.
    digest = hashlib.sha256(domain.encode("ascii")).hexdigest()[:16]
    name = f"suitemod-{domain[:80]}-{digest}"
    path = SITES / f"{name}.conf"
    certificate = CERTIFICATES / name

    with LOCK.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise RuntimeError(f"The Nginx configuration path is already in use at {path}.")
        original = path.read_text() if path.exists() else None
        # Existing managed sites use the old capitalization. Still require the exact domain and port.
        owner = site_owner(domain, port)
        if original is not None and not original.startswith((owner, owner.replace("Suitemod", "SuiteMod", 1))):
            raise RuntimeError(f"{domain} already has an Nginx configuration at {path}. Check its owner and upstream port.")

        if not WEBROOT.exists():
            WEBROOT.mkdir()
            WEBROOT.chmod(0o755)
        existing_certificate = (certificate / "fullchain.pem").is_file() and (certificate / "privkey.pem").is_file()
        initial = site_config(domain, port, certificate if existing_certificate else None)

        try:
            if initial != original:
                write_site(path, initial)
            reload_site(path, domain)
            subprocess.run([
                "certbot", "certonly", "--non-interactive", "--agree-tos", "--email", email,
                "--webroot", "--webroot-path", str(WEBROOT), "--cert-name", name, "--domains", domain,
                "--keep-until-expiring", "--no-directory-hooks", "--deploy-hook", "systemctl reload nginx",
            ], check=True)
            if not existing_certificate:
                write_site(path, site_config(domain, port, certificate))
                reload_site(path, domain)
        except (OSError, RuntimeError, subprocess.CalledProcessError, KeyboardInterrupt):
            if path.exists() and path.read_text() != original:
                write_site(path, original)
                subprocess.run(["systemctl", "reload", "nginx"], check=False)
            raise

        subprocess.run(["systemctl", "enable", "--now", "certbot.timer"], check=True)
        subprocess.run(["systemctl", "is-active", "--quiet", "certbot.timer"], check=True)
        subprocess.run([
            "certbot", "renew", "--cert-name", name, "--dry-run", "--no-directory-hooks", "--no-random-sleep-on-renew",
        ], check=True)
    print(f"HTTPS configured for {domain}. The Certbot renewal timer and dry run passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True, type=domain_name)
    parser.add_argument("--email", required=True, type=contact_email)
    parser.add_argument("--port", required=True, type=http_port)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run the Nginx and Certbot setup with sudo.")
    # Only use system packages for the privileged proxy and renewal commands.
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    try:
        configure(args.domain, args.email, args.port)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"HTTPS setup needs attention. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
