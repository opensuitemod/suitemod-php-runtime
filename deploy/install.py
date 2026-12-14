#!/usr/bin/env python3
"""Install a Suitemod Compose application with optional managed HTTPS."""
import argparse
import base64
import fcntl
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from configure_https import contact_email, domain_name, http_port


def public_url(value):
    try:
        url = urlsplit(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use an HTTP or HTTPS origin.") from error
    authority = r"(?:[a-zA-Z0-9._-]+|\[[0-9a-fA-F:]+\])(?::[0-9]{1,5})?"
    if (url.scheme not in ("http", "https") or not re.fullmatch(authority, url.netloc)
            or url.path not in ("", "/") or url.query or url.fragment or re.search(r"\s", value)):
        raise argparse.ArgumentTypeError("Use an HTTP or HTTPS origin such as https://school.example.org.")
    try:
        if url.port == 0:
            raise ValueError("Invalid port")
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use a URL with a valid port.") from error
    return f"{url.scheme}://{url.netloc}"


def project_name(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
        raise argparse.ArgumentTypeError("Use a Compose project name such as school-east.")
    return value


def read_recipe(directory):
    recipe = json.loads((directory / "docker/install.json").read_text())
    if not isinstance(recipe, list) or not recipe or not all(
        isinstance(command, list) and command and all(isinstance(arg, str) and arg for arg in command)
        for command in recipe
    ):
        raise ValueError("docker/install.json must contain the application's Compose setup commands.")
    return recipe


def read_example(directory):
    lines = (directory / "docker/example.env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if line.strip() and not line.lstrip().startswith("#"))


def new_environment(path, example, args, env):
    project = args.project_name or project_name(example["COMPOSE_PROJECT_NAME"])
    port = args.port or http_port(example["HTTP_PORT"])
    url = args.url or (f"https://{args.domain}" if args.domain else None)
    url = url or (f"http://127.0.0.1:{port}" if args.port else public_url(example["APP_URL"]))
    if args.domain and port in (80, 443):
        raise ValueError("Select a loopback application port other than 80 or 443.")

    # A missing .env must never result in new secrets for an existing installation.
    label = f"label=com.docker.compose.project={project}"
    for command in (["container", "ls", "--all"], ["volume", "ls"]):
        matches = subprocess.check_output(["docker", *command, "--filter", label, "--quiet"], env=env)
        if matches.strip():
            raise ValueError(f"Compose project {project} already exists. Restore its .env or choose a new project name.")

    settings = {
        **example,
        "COMPOSE_PROJECT_NAME": project,
        "HTTP_PORT": str(port),
        "APP_URL": url,
        "APP_KEY": "base64:" + base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        "DB_PASSWORD": secrets.token_hex(32),
        "POSTGRES_ADMIN_PASSWORD": secrets.token_hex(32),
    }
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as staging:
        staging.writelines(f"{name}={value}\n" for name, value in settings.items())
        staging.flush()
        os.link(staging.name, path)


def check_https(domain):
    connection = HTTPSConnection(domain, timeout=15)
    try:
        connection.request("GET", "/up")
        status = connection.getresponse().status
        if status != 200:
            raise ValueError(f"https://{domain}/up returned HTTP {status}. Check the app and the public proxy route.")
    except (OSError, HTTPException) as error:
        raise ValueError(f"Could not confirm https://{domain}/up. Check public DNS and HTTPS reachability. {error}") from error
    finally:
        connection.close()


def compose_environment(example, dotenv):
    # Shell variables outrank --env-file. Protect saved settings even if the
    # current bundle no longer includes them in its example.
    owned = set(example) | {"COMPOSE_PROJECT_NAME", "APP_URL", "HTTP_PORT",
                            "APP_KEY", "DB_PASSWORD", "POSTGRES_ADMIN_PASSWORD"}
    if dotenv.exists():
        owned.update(re.findall(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=",
                                dotenv.read_text(), re.MULTILINE))
    return {name: value for name, value in os.environ.items() if name not in owned}


def require_local_docker(env):
    endpoint = env.get("DOCKER_HOST") if not env.get("DOCKER_CONTEXT") else None
    if not endpoint:
        endpoint = subprocess.check_output([
            "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}",
        ], text=True, env=env).strip()
    if not endpoint.startswith("unix://"):
        raise ValueError("Managed HTTPS needs Docker and the Nginx proxy on this host.")


def validate_config(config, args):
    services = config["services"]
    app = services["app"]
    url = public_url(app["environment"]["APP_URL"] or "")
    if app.get("ports") or app.get("network_mode") == "host":
        raise ValueError("Keep the PHP-FPM app service on the internal Compose network without published ports.")
    web = services["web"]
    ports = web.get("ports", [])
    if (web.get("network_mode") == "host" or len(ports) != 1 or ports[0].get("host_ip") != "127.0.0.1"
            or ports[0].get("target") != 80 or ports[0].get("protocol", "tcp") != "tcp"
            or not ports[0].get("published")):
        raise ValueError("The web service must publish only one HTTP port, bound to 127.0.0.1.")
    port = http_port(str(ports[0]["published"]))
    requested_url = f"https://{args.domain}" if args.domain else args.url
    for requested, configured, key in (
        (requested_url, url, "APP_URL"), (args.port, port, "HTTP_PORT"),
        (args.project_name, config["name"], "COMPOSE_PROJECT_NAME"),
    ):
        if requested is not None and requested != configured:
            raise ValueError(f"The requested setting differs from {key} in .env. Use the saved value or update .env explicitly.")

    if args.domain and port in (80, 443):
        raise ValueError("Select a loopback application port other than 80 or 443.")
    return url, port


def install(args):
    directory = args.directory.resolve()
    recipe = read_recipe(directory)
    example = read_example(directory)
    dotenv = directory / ".env"
    compose_file = directory / "compose.yaml"
    compose = ["docker", "compose", "--env-file", str(dotenv), "-f", str(compose_file)]

    with compose_file.open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        env = compose_environment(example, dotenv)
        if args.domain:
            require_local_docker(env)
        if not dotenv.exists():
            new_environment(dotenv, example, args, env)
        config = json.loads(subprocess.check_output([*compose, "config", "--format", "json"], env=env))
        url, port = validate_config(config, args)

        for command in [*recipe, ["up", "-d", "--wait"]]:
            subprocess.run(compose + command, env=env, check=True)

        if args.domain:
            https_setup = Path(__file__).resolve().with_name("configure_https.py")
            elevation = ["sudo", "--"] if os.geteuid() != 0 else []
            subprocess.run([
                *elevation, "/usr/bin/python3", "-I", str(https_setup),
                "--domain", args.domain, "--email", args.email, "--port", str(port),
            ], check=True)
            check_https(args.domain)
            print(f"Public HTTPS health verified at {url}/up")
        print(f"Compose services are ready. Application URL is {url}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path.cwd(), help="Directory with compose.yaml")
    parser.add_argument("--project-name", type=project_name, help="Compose project name for a new installation")
    parser.add_argument("--port", type=http_port, help="Host loopback port for a new installation")
    origin = parser.add_mutually_exclusive_group()
    origin.add_argument("--url", type=public_url, help="Public URL served by your own proxy")
    origin.add_argument("--domain", type=domain_name, help="Configure Nginx and accept the Let's Encrypt terms for this domain")
    parser.add_argument("--email", type=contact_email, help="Let's Encrypt contact email for --domain")
    args = parser.parse_args()
    if bool(args.domain) != bool(args.email):
        parser.error("Use --domain and --email together for managed HTTPS.")

    try:
        install(args)
    except BlockingIOError:
        print("An installer is already running in this directory.", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, argparse.ArgumentTypeError, subprocess.CalledProcessError) as error:
        print(f"Installation needs attention. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
