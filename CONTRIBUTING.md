# Contributing to OpenFont

Thanks for your interest in contributing! OpenFont is an MIT-licensed, local-first handwriting & AI font studio.

## Development Setup

```bash
git clone https://github.com/tepjey/openfont.git
cd openfont
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

Run the app in debug mode with auto-reload:
```bash
python app.py --dev
```

## Running Tests & Linting

```bash
python -m pytest -q
ruff check .
```

## Guidelines

- Keep the frontend zero-build (vanilla HTML/CSS/ES modules under `static/js/`) so anyone can run OpenFont with Python alone.
- Keep backend endpoints modular in Flask Blueprints under `openfont/web/routes/`.
- Keep everything local-first—do not introduce telemetry, tracking, or external font/script CDNs.
- Add tests under `tests/` for new backend functionality or bug fixes.
- Open an issue first for large architectural changes so we can align on the approach.
