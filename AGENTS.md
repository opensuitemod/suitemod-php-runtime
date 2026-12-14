# Suitemod PHP Runtime

Work from the repository root. The [README](README.md) covers prerequisites,
Docker targets and the application layout. Keep the PHP CLI, PHP-FPM and
Nginx images reusable. Applications own their dependencies, migrations,
persistent data and setup commands.

- Keep FastCGI internal and publish HTTP only on loopback. Serve only public
  files and uploads through Nginx.
- Follow the [installer contract](deploy/README.md). Preserve existing secrets
  and project identity on retries. Use disposable Compose projects for testing.
- For installer changes, run `python3 -B -m unittest discover -s deploy`.
  Before submitting runtime changes, run `python3 -B tests/verify.py` once.
  It includes the installer tests and needs no other checkout.
- The automated checks simulate certificate issuance. Test live HTTPS changes
  only on a disposable proxy you control, including renewal and rollback.

Describe which image or installer behavior changed and which checks you ran.
Publishing images or tags and deploying applications require explicit approval.
