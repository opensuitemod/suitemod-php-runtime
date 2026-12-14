"""Verify the runtime from a standalone checkout against a disposable Compose host."""
import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTICES = {
    "development": ["docker-library-php/LICENSE", "php/README.REDIST.BINS"],
    "fpm": ["docker-library-php/LICENSE", "php/README.REDIST.BINS", "php/sapi/fpm/LICENSE",
            "php/ext/hash/hash_sha_ni.c.NOTICE"],
    "web": ["nginx-docker-nginx/LICENSE"],
}
EXTENSIONS = """
foreach (['bcmath', 'gd', 'intl', 'mbstring', 'pcntl', 'pdo_pgsql', 'zip'] as $name) {
    if (!extension_loaded($name)) {
        throw new RuntimeException("Missing PHP extension: $name");
    }
}
if (!gd_info()['JPEG Support'] || !gd_info()['FreeType Support']) {
    throw new RuntimeException('GD needs JPEG and FreeType support');
}
"""


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def request(port, path, expected, *, headers=None, payload=None, reconnect=False):
    # Nginx refreshes the app service address through Docker DNS every five seconds.
    deadline = time.monotonic() + 20
    while True:
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            connection.request("POST" if payload else "GET", path, body=payload, headers=headers or {})
            response = connection.getresponse()
            body = response.read()
        finally:
            connection.close()
        if reconnect and response.status in (502, 504) and time.monotonic() < deadline:
            time.sleep(1)
            continue
        if expected is None:
            if response.status not in (403, 404):
                raise RuntimeError(f"{path} should be blocked, got HTTP {response.status}")
        elif response.status != 200 or body != expected:
            raise RuntimeError(f"{path} returned {response.status} {body[:120]!r}, expected 200 {expected!r}")
        return


def check_host(directory, project):
    shutil.copytree(ROOT / "tests/host", directory, ignore=shutil.ignore_patterns(".env"))
    public = directory / "public"
    uploads = directory / "uploads"
    uploads.mkdir()
    (public / "asset.txt").write_text("static")
    (uploads / "image.txt").write_text("upload")
    (uploads / "link.txt").symlink_to("image.txt")
    (uploads / "script.php").write_text("private")
    (uploads / ".hidden").write_text("private")

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    install = [sys.executable, "-B", ROOT / "deploy/install.py", "--directory", directory,
               "--project-name", project, "--port", str(port)]
    compose = ["docker", "compose", "-p", project, "--env-file", directory / ".env", "-f", directory / "compose.yaml"]
    try:
        run(*install)
        saved = (directory / ".env").read_bytes()
        subprocess.run(install, cwd=ROOT, check=True, env={**os.environ, "APP_KEY": "unrelated-shell-value"})
        if saved != (directory / ".env").read_bytes():
            raise RuntimeError("Installer changed the environment on retry")
        saved_key = dict(line.split(b"=", 1) for line in saved.splitlines())[b"APP_KEY"]
        digest = subprocess.check_output([*compose, "exec", "-T", "app", "php", "-r",
                                          'echo hash("sha256", getenv("APP_KEY"));'], text=True)
        if sha256(saved_key).hexdigest() != digest:
            raise RuntimeError("Running app did not use the saved key")
        run(*compose, "exec", "-T", "web", "nginx", "-t")
        origin = f"http://127.0.0.1:{port}"
        request(port, "/orders?page=2", f"{origin}/orders?page=2 https=on".encode(),
                headers={"X-Forwarded-Proto": "https"})
        size = 5 * 1024 * 1024
        request(port, "/upload", str(size).encode(),
                headers={"Content-Type": "multipart/form-data; boundary=fixture"},
                payload=(b'--fixture\r\nContent-Disposition: form-data; name="file"; filename="data.csv"\r\n'
                         b'Content-Type: text/csv\r\n\r\n' + b'x' * size + b'\r\n--fixture--\r\n'))
        request(port, "/asset.txt", b"static")
        request(port, "/storage/image.txt", b"upload")
        for name in ("link.txt", "script.php", ".hidden"):
            request(port, f"/storage/{name}", None)
        # Overlap containers so the replacement cannot reuse the old IP.
        original = subprocess.check_output([*compose, "ps", "-q", "app"], text=True).strip()
        run(*compose, "up", "-d", "--no-deps", "--no-recreate", "--scale", "app=2", "app")
        run("docker", "stop", "--timeout", "5", original)
        request(port, "/up", f"{origin}/up https=off".encode(), reconnect=True)
    finally:
        if (directory / ".env").exists():
            run(*compose, "down", "--volumes", "--timeout", "5")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", help="Test an existing local repository tagged development, fpm and web")
    args = parser.parse_args()
    # Let container users read fixture files even with a restrictive developer umask.
    # TemporaryDirectory and the installer's secrets still have private permissions.
    os.umask(0o022)
    for key in list(os.environ):
        if key.startswith("COMPOSE_") or key in ("APP_URL", "HTTP_PORT", "APP_KEY"):
            del os.environ[key]
    run(sys.executable, "-B", "-m", "unittest", "discover", "-s", "deploy")
    run("docker", "compose", "-f", "compose.packages.yaml", "--profile", "*", "config", "--quiet")
    project = "runtime-" + secrets.token_hex(6)
    images = []
    try:
        for target in ("development", "fpm", "web"):
            image = f"{project}:{target}"
            if args.images:
                run("docker", "tag", f"{args.images}:{target}", image)
            else:
                run("docker", "build", "--target", target, "--tag", image, ".")
            images.append(image)
            run("docker", "run", "--rm", "--entrypoint", "sh", image, "-ec",
                'cd /usr/local/share/licenses && for file do test -s "$file" || { echo "Missing $file"; exit 1; }; done',
                "sh", "suitemod-php-runtime/LICENSE", *NOTICES[target])
            if target in ("fpm", "web"):
                run("docker", "run", "--rm", "--entrypoint", "sh", image, "-ec",
                    'test "$(id -u)" != 0 && ! command -v gcc && ! command -v make')
            if target != "web":
                run("docker", "run", "--rm", image, "php", "-r", EXTENSIONS)
            if target == "development":
                run("docker", "run", "--rm", image, "composer", "--version")
        with tempfile.TemporaryDirectory() as tmp:
            check_host(Path(tmp) / "host", project)
    finally:
        if images:
            run("docker", "image", "rm", *images)
    print("Runtime checks passed.")


if __name__ == "__main__":
    main()
