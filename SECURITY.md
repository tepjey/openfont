# Security Policy

## Local-First Design
OpenFont is designed to run on `127.0.0.1` (localhost) by default, with:
- Host & Origin validation (`ALLOWED_HOSTS`) to prevent DNS rebinding and cross-site requests.
- Strict Content-Security-Policy (`script-src 'self'`, `frame-ancestors 'none'`).
- Upload size limits (`MAX_UPLOAD_MB`), Pillow decompression-bomb guards, and zip-slip protection on `.openfont.zip` imports.
- API keys entered in the UI stay in browser `localStorage` and are never written to `data/project.json`.

## Reporting a Vulnerability
If you find a security issue, please **do not** open a public issue. Use GitHub's private vulnerability reporting on [tepjey/openfont/security](https://github.com/tepjey/openfont/security) or contact the maintainer privately, including steps to reproduce.
