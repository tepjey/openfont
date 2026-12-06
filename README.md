<div align="center">

<img src="docs/openfont-banner.png" alt="OpenFont — Handwriting & AI Font Studio" width="100%" />

# OpenFont

**Turn your handwriting—or a style prompt—into an installable TrueType (`.ttf`) & Web (`.woff2`) font with 3 contextual alternates per character, and render realistic handwritten notes.**

Free, MIT-licensed, and 100% local-first.

[![CI](https://github.com/tepjey/openfont/actions/workflows/ci.yml/badge.svg)](https://github.com/tepjey/openfont/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-243863.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-15803d.svg)](LICENSE)
[![100% Local](https://img.shields.io/badge/privacy-100%25%20local-3b5998.svg)](#privacy--ownership)
[![Support on Ko-fi](https://img.shields.io/badge/Ko--fi-Support-ff5e5b.svg?logo=ko-fi&logoColor=white)](https://ko-fi.com/tepjey)

[Quick Start](#-quick-start) · [Features](#-features) · [Architecture](#-project-architecture) · [Configuration](#-configuration) · [FAQ](#-faq)

</div>

---

## ⚡ Quick Start

Requires **Python 3.10 or newer** ([download](https://www.python.org/downloads/); on Windows, check *"Add python.exe to PATH"*).

| Platform | Command / Action |
| :--- | :--- |
| **Windows** | Double-click `run.bat` |
| **macOS / Linux** | Run `./run.sh` |

On first launch, the launcher creates a `.venv`, installs dependencies, and opens **`http://127.0.0.1:5000`** in your browser.

<details>
<summary>Manual Python or Docker Compose setup</summary>

**Manual Python:**
```bash
pip install -r requirements.txt
python app.py            # --help for --port, --host, --data-dir, --no-browser, --dev
```

**Docker Compose:**
```bash
docker compose up -d     # open http://127.0.0.1:5000 (projects persist in openfont-data)
```

</details>

---

## ✨ Features

### 🏠 Home Dashboard
- **Multi-Project Studio:** Manage multiple font projects, view active glyph coverage, preview a live font specimen, and export/import portable `.openfont.zip` archives.

### 🧭 Explore & Font Finder
- **Built-in Starter Fonts:** Download 6 ready-to-use offline fonts (`.ttf` & `.woff2`), including bundled *Plus Jakarta Sans* (SIL OFL 1.1) and 5 OpenFont starter styles—or click **Open in Lab** to customize any starter font.
- **Font Finder:** Drop or upload an image containing text and OpenFont detects its visual traits (via **AI Vision** when configured, or **local OpenCV** feature matching) and returns the **top 3 similar Google Fonts** with accuracy scores.

### 🧪 Lab (`1. Create` → `2. Review` → `3. Build`)
1. **Create Letters:**
   - **From Handwriting (Default):** Print the 3-page ArUco-tracked PDF template, fill it in with a dark pen, and upload scans or mobile camera photos.
   - **Style Prompt / AI:** Use the **Offline Style Engine** (no API key required) or connect **Google Gemini**, any **OpenAI-compatible API** (OpenAI, OpenRouter, Groq, LM Studio), or **Ollama** (`http://localhost:11434`). Supports 11-character **Sample Preview with Style Lock**, batched generation, and per-glyph regeneration.
2. **Review Glyphs:** Filter by category (`A–Z`, `a–z`, `0–9`, punctuation) or automatic quality flags (`empty`, `edge`, `off-baseline`), inspect all 3 variants per character, and toggle or regenerate individual letters.
3. **Build & Export:** Set your font metadata (Family, Designer, Version, License — *"You own this font"* by default), build `.ttf` + `.woff2` with OpenType `calt` contextual alternates, test live in-browser, and copy a ready-to-use `@font-face` CSS snippet.

### 📝 Notes Studio
- Write multi-page handwritten notes using your built font on **A4**, **Letter**, or **your own uploaded paper image** (with automatic ruled-line detection).
- Customize ink color, font size, ruled lines, baseline lift, and natural word-mistake simulation, then export as **PNG** (single image or `.zip` for multi-page) or **PDF**.

---

## 🧱 Project Architecture

```text
OpenFont/
├── app.py                     # Thin CLI & WSGI entrypoint (create_app, main)
├── openfont/
│   ├── web/
│   │   ├── __init__.py        # Flask app factory, security headers, CLI
│   │   ├── helpers.py         # Shared route helpers
│   │   └── routes/            # Blueprints: projects, lab, explore, notes
│   ├── aifont.py              # Offline Style Engine & AI provider batch generator
│   ├── catalog.py             # Explore starter font catalog & on-demand builder
│   ├── extract.py             # ArUco perspective warp & glyph extraction
│   ├── fontbuild.py           # Vector trace -> TrueType (.ttf) & WOFF2 + OpenType calt
│   ├── fontfinder.py          # Hybrid AI Vision + OpenCV Google Fonts matcher
│   ├── notes.py               # Multi-page handwritten note renderer & rule detector
│   ├── projects.py            # Multi-project manager & .zip import/export
│   ├── store.py               # Atomic per-project state & glyph storage
│   └── template.py            # Printable 3-page ArUco PDF template generator
├── static/
│   ├── index.html             # Single-page app shell
│   ├── styles.css             # Frosted light/dark theme & responsive layout
│   └── js/                    # Native ES modules (main, home, explore, lab, notes, modals, api, state)
└── tests/                     # Pytest suite (102 tests across core, web, and fixtures)
```

---

## 🔒 Privacy & Ownership

- **Everything stays on your machine.** No accounts, no telemetry, no analytics, and no external font/script CDNs.
- **Your fonts belong to you.** All generated `.ttf` / `.woff2` files and notes are yours for personal or commercial use.
- **Bring Your Own Key (BYOK):** Cloud AI keys (Gemini or OpenAI-compatible) stay in your browser's `localStorage`—never saved to `data/project.json`—and requests go directly from your machine to your chosen provider.

---

## ⚙️ Configuration

Copy `.env.example` to `.env` to customize `HOST`, `PORT`, `DATA_DIR`, upload size limits, or default AI provider keys. Real environment variables override `.env`.

> **Mobile Camera Upload on LAN:** Set `HOST=0.0.0.0` and add your computer's LAN IP to `ALLOWED_HOSTS` in `.env`—only do this on trusted networks.

---

## ❓ FAQ

- **How do I install my font?** Double-click the downloaded `.ttf` and click **Install**. In Microsoft Word, select your text → **Font > Advanced** → enable **Use Contextual Alternates** so repeated letters automatically vary.
- **Where are projects stored?** In `data/projects/<slug>/` (legacy single-project `data/` folders migrate automatically).
- **How do I run tests & lint?**
  ```bash
  python -m pytest -q
  ruff check .
  ```

---

## 📄 License & Support

Released under the [MIT License](LICENSE). Bundled *Plus Jakarta Sans* is licensed under [SIL OFL 1.1](openfont/assets/OFL.txt).

If OpenFont saved you time, consider supporting development on [Ko-fi](https://ko-fi.com/tepjey).
