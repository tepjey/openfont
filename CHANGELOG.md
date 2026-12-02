# Changelog

## 0.2.0 — 2026-12-03
- **Portability & Packaging:** Bundled SIL OFL `Plus Jakarta Sans` for template labels and UI (no Windows font dependency), added `waitress` production server, `openfont/config.py` (`.env` + env vars), `pyproject.toml`, `run.bat` / `run.sh` auto-venv launchers, `Dockerfile` & `compose.yaml`, and strict CSP/security headers.
- **Multi-Project & Web Export:** Added multi-project storage under `data/projects/<slug>/` with automatic legacy migration, `.openfont.zip` export/import, font ownership metadata (`designer`, `version`, `license`), WOFF2 export, and copy-paste `@font-face` CSS snippet.
- **AI & Style Engine Upgrade:** Added Catmull-Rom curve smoothing, pen-pressure stroke tapering, ink/pencil textures, SVG path (`M/L/Q/C/Z`) parsing, skeleton-guided LLM restyling, style locking, batched progress + cancel, and automatic glyph quality checks.
- **UI/UX Redesign:** Swiss Minimalist light & dark theme (`ui-ux-pro-max`), Projects Home Dashboard, hash-routed stepper (`Create → Review → Build → Notes`), 44×44px touch targets, arrow-key navigation, native `<dialog>` modals, and Glyph Inspector.

## 0.1.0
- Initial local handwriting-to-TTF web app with 3-variant OpenType `calt` contextual alternates and Notes renderer.
