import argparse
import json
import os
import stat
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import configure_https
import install


class InstallerSecretsTest(unittest.TestCase):
    def test_initial_environment_is_private_and_cannot_replace_existing_secrets(self):
        args = argparse.Namespace(project_name="school-east", port=8123, domain="school.example.org", url=None)
        example = {"COMPOSE_PROJECT_NAME": "school", "HTTP_PORT": "8030", "APP_URL": "http://127.0.0.1:8030"}
        with TemporaryDirectory() as directory, patch("subprocess.check_output", return_value=b""):
            env = Path(directory) / ".env"
            install.new_environment(env, example, args, {})
            original = env.read_text()
            self.assertEqual(stat.S_IMODE(os.stat(env).st_mode), 0o600)
            self.assertIn("APP_URL=https://school.example.org\n", original)
            self.assertIn("HTTP_PORT=8123\n", original)
            self.assertIn("COMPOSE_PROJECT_NAME=school-east\n", original)
            with self.assertRaises(FileExistsError):
                install.new_environment(env, example, args, {})
            self.assertEqual(env.read_text(), original)

    def test_existing_compose_project_requires_original_environment(self):
        args = argparse.Namespace(project_name="school", port=8123, domain=None, url=None)
        example = {"APP_URL": "http://127.0.0.1:8030"}
        with TemporaryDirectory() as directory, patch("subprocess.check_output", return_value=b"existing-volume\n"):
            env = Path(directory) / ".env"
            with self.assertRaisesRegex(ValueError, "Restore its .env"):
                install.new_environment(env, example, args, {})
            self.assertFalse(env.exists())

    def test_application_and_extra_web_ports_must_stay_private(self):
        app = {"environment": {"APP_URL": "https://school.example.org"}}
        web = {"ports": [{"host_ip": "127.0.0.1", "published": "8030", "target": 80}]}
        config = {"name": "school", "services": {"app": app, "web": web}}
        args = argparse.Namespace(domain=None, url=None, project_name=None, port=None)
        web["ports"].append({"published": "8080", "target": 80})
        with self.assertRaisesRegex(ValueError, "127.0.0.1"):
            install.validate_config(config, args)
        web["ports"].pop()
        app["ports"] = [{"published": "9000", "target": 9000}]
        with self.assertRaisesRegex(ValueError, "PHP-FPM"):
            install.validate_config(config, args)

    def test_installer_sets_up_https_only_after_compose_is_ready(self):
        domain = "school.example.org"
        commands = []

        def output(command, **_):
            if command[1:3] == ["context", "inspect"]:
                return "unix:///var/run/docker.sock"
            self.assertEqual(command[-3:], ["config", "--format", "json"])
            return json.dumps({"name": "school", "services": {
                "app": {"environment": {"APP_URL": f"https://{domain}/"}},
                "web": {"ports": [{"host_ip": "127.0.0.1", "published": "8030", "target": 80}]},
            }})

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docker").mkdir()
            (root / "compose.yaml").touch()
            (root / "docker/install.json").write_text('[["run", "--rm", "app", "install"]]')
            (root / "docker/example.env").write_text("APP_URL=http://127.0.0.1:8030\n")
            dotenv = root / ".env"
            dotenv.write_text(f"APP_URL=https://{domain}\nAPP_KEY=original-key\n")
            args = argparse.Namespace(directory=root, domain=domain, email="admin@example.org", url=None,
                                      project_name=None, port=None)
            with patch.dict(os.environ, {"DOCKER_HOST": "unix:///var/run/docker.sock"}), \
                    patch("subprocess.check_output", side_effect=output), \
                    patch("os.geteuid", return_value=1000), \
                    patch("subprocess.run", side_effect=lambda command, **_: commands.append(command)), \
                    patch.object(install, "check_https", side_effect=lambda host: commands.append(["verify", host])):
                install.install(args)
            self.assertEqual(commands[0][-4:], ["run", "--rm", "app", "install"])
            self.assertEqual(commands[1][-3:], ["up", "-d", "--wait"])
            self.assertEqual(commands[2][:4], ["sudo", "--", "/usr/bin/python3", "-I"])
            self.assertEqual(commands[2][-6:], ["--domain", domain, "--email", args.email, "--port", "8030"])
            self.assertEqual(commands[3], ["verify", domain])
            self.assertIn("APP_KEY=original-key\n", dotenv.read_text())


class HttpsSiteTest(unittest.TestCase):
    def test_hostname_must_be_safe_for_nginx(self):
        self.assertEqual(configure_https.domain_name("School.example.org."), "school.example.org")
        for domain in ["school.example.org;", "*.example.org", "127.0.0.1", "https://school.example.org"]:
            with self.subTest(domain=domain), self.assertRaises(argparse.ArgumentTypeError):
                configure_https.domain_name(domain)

    def test_failed_first_certificate_restores_site_directory(self):
        def run(command, **_):
            if command[:2] == ["certbot", "certonly"]:
                raise subprocess.CalledProcessError(1, command)
            return subprocess.CompletedProcess(command, 0)

        with TemporaryDirectory() as directory:
            root = Path(directory)
            sites = root / "sites"
            sites.mkdir()
            existing = sites / "operator.conf"
            existing.write_text("# existing operator configuration\n")
            with patch.multiple(configure_https, SITES=sites, WEBROOT=root / "acme", LOCK=root / "lock",
                                CERTIFICATES=root / "certificates"), patch.object(configure_https, "reload_site"), \
                    patch("subprocess.run", side_effect=run), self.assertRaises(subprocess.CalledProcessError):
                configure_https.configure("school.example.org", "admin@example.org", 8030)
            self.assertEqual(list(sites.iterdir()), [existing])
            self.assertEqual(existing.read_text(), "# existing operator configuration\n")

    def test_retry_rechecks_an_existing_site_before_running_certbot(self):
        domain = "school.example.org"
        commands = []
        conflict = False

        with TemporaryDirectory() as directory:
            root = Path(directory)
            sites = root / "sites"
            sites.mkdir()
            certificates = root / "certificates"

            def run(command, **_):
                commands.append(command)
                if command == ["nginx", "-T"]:
                    [site] = sites.glob("*.conf")
                    warning = f'conflicting server name "{domain}"' if conflict else ""
                    return subprocess.CompletedProcess(command, 0, f"# configuration file {site}:\n", warning)
                if command[:2] == ["certbot", "certonly"]:
                    certificate = certificates / command[command.index("--cert-name") + 1]
                    certificate.mkdir(parents=True, exist_ok=True)
                    (certificate / "fullchain.pem").touch()
                    (certificate / "privkey.pem").touch()
                return subprocess.CompletedProcess(command, 0)

            with patch.multiple(configure_https, SITES=sites, WEBROOT=root / "acme", LOCK=root / "lock",
                                CERTIFICATES=certificates), patch("subprocess.run", side_effect=run):
                configure_https.configure(domain, "admin@example.org", 8030)
                [site] = sites.glob("*.conf")
                original = site.read_text()
                self.assertTrue(original.startswith(f"# Managed by Suitemod for {domain} at 127.0.0.1:8030\n"))
                previous = original.replace("Suitemod", "SuiteMod", 1)
                site.write_text(previous)
                with self.assertRaisesRegex(RuntimeError, "upstream port"):
                    configure_https.configure(domain, "admin@example.org", 8031)
                self.assertEqual(site.read_text(), previous)
                conflict = True
                commands.clear()
                with self.assertRaisesRegex(RuntimeError, "already serves"):
                    configure_https.configure(domain, "admin@example.org", 8030)
                self.assertIn(["nginx", "-T"], commands)
                self.assertFalse(any(command[0] == "certbot" for command in commands))
                self.assertEqual(site.read_text(), previous)
                conflict = False
                configure_https.configure(domain, "admin@example.org", 8030)
                self.assertEqual(site.read_text(), original)
