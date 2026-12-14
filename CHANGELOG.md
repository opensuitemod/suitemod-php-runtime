# Changelog

## 1.0.0

- Include the PHP redistribution notices and upstream container licenses in the images.
- Pin base images by digest and provide Composer 2.11.4 in the development image.
- Run PHP-FPM and Nginx as unprivileged users. Keep build tools out of PHP-FPM.
  Existing applications must prepare writable storage and caches before startup.
- Add native Linux AMD64 and ARM64 checks, scheduled vulnerability scans
  and a manual release workflow for signed images with software inventories
  and build provenance.
- Support 5 MiB file uploads within an 8 MiB request and limit FastCGI
  connection attempts to two seconds while the application address changes.
- Run package development commands with Composer and optional PostgreSQL services.
- Install Compose application bundles with generated secrets and reuse the saved
  environment on retry, even with conflicting shell variables. Keep PHP-FPM
  internal and bind the web service to a single loopback HTTP port.
- Configure optional HTTPS with Nginx and Certbot on supported systemd hosts.
