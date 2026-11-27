# OpenFont

Turn your handwriting into an installable font, and write handwritten-looking notes with it. Runs entirely on your computer.

## Run

```
python app.py
```

This opens http://127.0.0.1:5000. Requires Python 3.12 with `opencv-python` (4.7+), `Pillow`, `fontTools`, `Flask` and `numpy`.

## Steps

1. **Print the template.** It has 3 pages; each page is one version of every character.
2. **Fill it in by hand.** Use a dark pen. Keep each character inside its box and sit letters on the blue baseline tick.
3. **Photograph or scan each page and upload it.** All 4 black corner squares must be visible.
4. **Check your letters.** Click any bad version to leave it out. Use the ink slider if strokes look too thin or blotchy.
5. **Build the font** and download the `.ttf`.
6. **Write notes** and download them as PNG or PDF. Paper: plain A4/Letter (optionally lined) or **Notebook**, a scanned two-page spread used alternately; text follows its rules and stays inside its margin lines.

## Installing the font

Double-click the `.ttf` and choose **Install**.

The font has 3 versions of each letter, and it switches between them automatically, so repeated letters look different:

- **Browsers:** switching is on by default.
- **Microsoft Word:** select the text, open Font > Advanced and tick **Use Contextual Alternates**.
- **Apps without contextual alternates:** you only get version 1 of each letter.

## Your data

Uploads, extracted letters, settings and the built font live in `data/`. Delete that folder to start over.

## Tests

```
python -m pytest -q
```
