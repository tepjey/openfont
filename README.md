# OpenFont

Turn your handwriting—or a style prompt—into an installable **TrueType (`.ttf`)** and **Web (`.woff2`)** font with 3 contextual variants per character, and write realistic handwritten notes with it. Free, MIT-licensed, and runs 100% locally on your computer.

- **Repository:** [tepjey/openfont](https://github.com/tepjey/openfont)
- **Support the project:** [Ko-fi (ko-fi.com/tepjey)](https://ko-fi.com/tepjey)

## Quick Start

You need **Python 3.10 or newer** ([download](https://www.python.org/downloads/); on Windows tick *"Add python.exe to PATH"*).

- **Windows:** double-click `run.bat`
- **macOS / Linux:** run `./run.sh`

On first run the launcher creates a private `.venv` folder and installs dependencies (about a minute, needs internet). After that it starts straight away and opens `http://127.0.0.1:5000` in your browser.

<details>
<summary>Manual install / Docker</summary>

```bash
pip install -r requirements.txt
python app.py            # --help for options: --port, --host, --data-dir, --no-browser, --dev
```

```bash
docker compose up -d     # open http://127.0.0.1:5000 ; projects persist in the openfont-data volume
```
</details>

## Features

- **Multi-Project Studio:** Manage multiple font projects from the Home Dashboard. Rename, duplicate, export (`.openfont.zip`), or import projects anytime.
- **Two Ways to Create Glyphs:**
  1. **From Your Handwriting:** Print the 3-page ArUco-tracked PDF template, fill it in with a dark pen, and photograph/scan each page (including direct mobile camera upload).
  2. **Style Prompt / AI:**
     - **Offline Style Engine (rule-based):** Works completely offline with no API key—generates smooth curved strokes with pen-pressure taper, calligraphic nib angles, and ink/pencil textures.
     - **Bring Your Own Key / Local LLM:** Click **AI Settings** to connect **Google Gemini**, any **OpenAI-compatible API** (OpenAI, OpenRouter, Groq, LM Studio), or **Ollama** (`http://localhost:11434`). Supports sample preview with **Style Lock**, batched generation with progress + cancel, and per-character regeneration.
- **Review & Glyph Inspector:** Filter characters by category or automatic quality flags (`empty`, `edge`, `off-baseline`), inspect large previews of all 3 variants, and toggle or regenerate individual letters.
- **Desktop & Web Export:** Set your own font metadata (Designer, Version, License — *"You own this font"* by default), download `.ttf` and `.woff2`, copy a ready-to-paste `@font-face` CSS snippet, and test live in the browser.
- **Notes Studio:** Write multi-page notes on **A4**, **Letter**, or **Notebook** paper with ink swatches, baseline lift, and natural mistake simulation, then export as **PNG** or **PDF**.
- **Light & Dark Mode:** Bundled offline `Plus Jakarta Sans` typography, keyboard navigation, and accessible native dialogs.

## Configuration

Copy `.env.example` to `.env` to customize the port, data directory, upload limit, or AI provider keys. Real environment variables override `.env`.

**Using your phone on the same Wi-Fi** (to photograph templates directly): set `HOST=0.0.0.0` and add your computer's LAN IP to `ALLOWED_HOSTS`. Only do this on networks you trust.

## Privacy & Ownership

- **Everything stays on your computer.** OpenFont has no accounts, no telemetry, no analytics, and no external font/script CDNs.
- **Your fonts belong to you.** All generated `.ttf` / `.woff2` files and notes are yours to use commercially or personally.
- **Bring Your Own Key (BYOK):** If you configure a cloud AI provider (Gemini or OpenAI-compatible), your API key stays in your browser's `localStorage` (never written to `data/project.json`) and requests go directly from your machine to the provider you chose.

## FAQ

- **How do I install the font?** Double-click the downloaded `.ttf` and choose **Install**. In Microsoft Word, select text → **Font > Advanced** → tick **Use Contextual Alternates** so repeated letters automatically vary.
- **Where is my data stored?** Projects live in `data/projects/<slug>/`. Legacy single-project `data/` folders are migrated automatically.
- **How do I run tests?**
  ```bash
  python -m pytest -q
  ```

## License

MIT — see [LICENSE](LICENSE). If OpenFont saved you time, you can support development at [ko-fi.com/tepjey](https://ko-fi.com/tepjey).
