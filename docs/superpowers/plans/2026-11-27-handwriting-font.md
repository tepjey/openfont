# Handwriting Font Tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local web app that turns a filled-in handwriting template into an installable `.ttf` with 3 versions per character, and renders handwritten-looking notes as PNG or PDF.

**Architecture:** There is one Python package, `openfont/`, with one module per pipeline stage: template, extract, trace, font build, notes. Each stage is a pure function over numpy arrays, images or paths. A thin Flask app, `app.py`, wires the stages to a single vanilla-JS page and persists state in `data/`.

**Tech Stack:** Python 3.12, OpenCV 5.0 (`cv2.aruco`), Pillow, fontTools (FontBuilder + feaLib), Flask 3.1, pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-handwriting-font-design.md`

## Global Constraints

- No new dependencies. Use only what is installed: `opencv`, `Pillow`, `fontTools`, `Flask`, `pytest`, `numpy`.
- No network calls. The server binds to `127.0.0.1` only.
- Character set: A–Z, a–z, 0–9 and `. , ! ? ' " - ( ) : ; & @ / # $ % * + = _`. There are 3 versions per character: version 0, 1 and 2.
- Template: A4 pages. Page N holds version N. The 4 corner ArUco markers come from `DICT_4X4_50` with IDs `page*4 + corner`, where corner is 0=TL, 1=TR, 2=BR, 3=BL.
- Font units: UPM 1000, ascender 700, descender −300, baseline at 70% of box height from the top, x-height guide at 42% from the top.
- Glyph names: the default is the fontTools production name (e.g. `A`, `a`, `period`). Alternates are `<name>.alt1` and `<name>.alt2`.
- On-disk glyph files are named by codepoint, `{cp:04X}_v{n}.png`, because Windows filenames are case-insensitive (`A` and `a` would collide).
- Not a git repo yet. Task 1 runs `git init`.

## Review Focus

1. **A photo where a corner marker is cut off, blurred or missing.** Expect a clear message naming which page or corner is missing, not a 500 error. The test goes in Task 3.
2. **A phone photo that is rotated 90° or 180°, or one that carries EXIF orientation.** Expect it to extract correctly, because the marker IDs fix the orientation. The test goes in Task 3.
3. **A partially filled template (empty boxes, or only 1 of 3 pages uploaded).** Expect the font to build anyway. Missing versions copy an available version, and characters with no version are left out of the cmap. The test goes in Task 5.
4. **Notes text containing characters the font lacks (`é`, emoji, tabs), blank lines, or one word longer than the line.** Expect unknown characters to be skipped, newlines kept, and long words hard-broken. The test goes in Task 6.
5. **`A` vs `a` file collisions on Windows.** Expect both to be stored and distinct. The test goes in Task 7.

---

### Task 1: Project scaffold + character set

**Files:**
- Create: `openfont/__init__.py` (empty), `openfont/charset.py`, `tests/test_charset.py`, `.gitignore` (`data/`, `__pycache__/`, `.pytest_cache/`)

**Interfaces:**
- Produces:
  - `CHARS: list[str]`: the ordered character set (about 82 entries).
  - `VARIANTS = 3`
  - `glyph_name(ch: str, variant: int) -> str`: returns `"a"`, `"a.alt1"` or `"a.alt2"`. Uses `fontTools.agl.UV2AGL`, falling back to `uniXXXX`.
  - `file_stem(ch: str, variant: int) -> str`: e.g. `"0041_v0"`.

- [ ] **Step 1: Run `git init` in the project root.**
- [ ] **Step 2: Write the failing tests.**

```python
def test_charset_contents():
    assert CHARS[:3] == ["A", "B", "C"] and "z" in CHARS and "9" in CHARS
    assert set(". , ! ? ' \" - ( ) : ; & @ / # $ % * + = _".split()) <= set(CHARS)
    assert len(CHARS) == len(set(CHARS))

def test_names():
    assert glyph_name("a", 0) == "a" and glyph_name("a", 2) == "a.alt2"
    assert glyph_name(".", 1) == "period.alt1"
    assert file_stem("A", 0) != file_stem("a", 0).lower()  # never case-collide
    assert file_stem("A", 1) == "0041_v1"
```

- [ ] **Step 3:** Run `pytest tests/test_charset.py -v`. Expect it to FAIL (ImportError).
- [ ] **Step 4:** Implement `openfont/charset.py`.
- [ ] **Step 5:** Run `pytest tests/test_charset.py -v`. Expect PASS.
- [ ] **Step 6:** Commit with message `feat: character set and glyph naming`.

### Task 2: Template PDF

**Files:**
- Create: `openfont/template.py`, `tests/test_template.py`

**Interfaces:**
- Consumes: `CHARS`, `VARIANTS`.
- Produces:
  - `DPI = 300`, `PAGE_PX = (2480, 3508)` (A4 at 300 dpi).
  - `MARKER_MM = 12`, `MARGIN_MM = 10`.
  - `GRID_COLS = 8`.
  - `box_rects() -> list[tuple[str, tuple[int,int,int,int]]]`: returns `(char, (x, y, w, h))` per box, in canonical page pixels. It is identical for every page.
  - `marker_centers(page: int) -> dict[int, tuple[float,float]]`: maps marker ID to its canonical center.
  - `render_page(page: int) -> PIL.Image.Image`: returns an RGB image of size `PAGE_PX`.
  - `make_template_pdf(path: str) -> None`: writes 3 pages using Pillow `save_all`.

Layout decisions:
- 8 columns × 11 rows. The header strip holds the instructions and the "Page N of 3 (version N+1)" label.
- Each cell is a box with a light-gray border. The character label is printed in gray *above* the box.
- Baseline and x-height guides are short ticks *outside* the left and right box edges. The guides never enter the crop area.
- Each box is about 20 mm × 18 mm.
- Markers come from `cv2.aruco.generateImageMarker`, placed at the 4 corners inside the margin.

- [ ] **Step 1: Write the failing tests.**

```python
def test_boxes_cover_charset_and_fit_page():
    rects = box_rects()
    assert [c for c, _ in rects] == CHARS
    for _, (x, y, w, h) in rects:
        assert 0 < x and x + w < PAGE_PX[0] and 0 < y and y + h < PAGE_PX[1]

def test_markers_detectable_on_rendered_page():
    img = np.array(render_page(1).convert("L"))
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50))
    _, ids, _ = det.detectMarkers(img)
    assert sorted(ids.flatten().tolist()) == [4, 5, 6, 7]

def test_pdf_has_three_pages(tmp_path):
    make_template_pdf(str(tmp_path / "t.pdf"))
    assert (tmp_path / "t.pdf").read_bytes().count(b"/Type /Page\n") + \
           (tmp_path / "t.pdf").read_bytes().count(b"/Type /Page ") >= 3
```

- [ ] **Step 2:** Run `pytest tests/test_template.py -v`. Expect FAIL.
- [ ] **Step 3:** Implement `openfont/template.py` per the interfaces.
- [ ] **Step 4:** Run `pytest tests/test_template.py -v`. Expect PASS. Open `t.pdf` once and check it visually.
- [ ] **Step 5:** Commit with message `feat: printable 3-page template`.

### Task 3: Extraction from photo/scan

**Files:**
- Create: `openfont/extract.py`, `tests/fixtures.py` (synthetic filled-page helper), `tests/test_extract.py`

**Interfaces:**
- Consumes: `box_rects`, `marker_centers`, `render_page`, `PAGE_PX`.
- Produces:
  - `class ExtractError(Exception)`: its message is human-readable, e.g. `"Couldn't find corner marker(s): bottom-left. Make sure all 4 corners are in the photo."`
  - `load_image(data: bytes) -> np.ndarray`: decodes to BGR and applies EXIF orientation via `PIL.ImageOps.exif_transpose`. If the image can't be decoded, it raises `ExtractError` (for example HEIC: "save as JPG or PNG").
  - `warp_page(img_bgr) -> tuple[int, np.ndarray]`: returns the page index and the grayscale page warped to `PAGE_PX`. It uses `cv2.findHomography` from detected marker centers to `marker_centers(page)`. It needs at least 3 markers of the same page and raises `ExtractError` otherwise.
  - `extract_glyphs(page_gray, threshold_offset: int = 0) -> dict[str, tuple[np.ndarray, list[str]]]`: maps each character to `(ink_mask uint8 0/255 of the full box-inner crop, flags)`. Flags come from `{"empty", "edge"}`.

Algorithm:
1. Crop each box inset by 1.2 mm.
2. Run `cv2.adaptiveThreshold(GAUSSIAN_C, THRESH_BINARY_INV, blockSize=51, C=15 + threshold_offset)`.
3. Drop connected components smaller than 30 px.
4. Flag `"empty"` if ink is below 40 px. Flag `"edge"` if ink touches the crop border.
5. Keep the full crop, not the bbox, so the vertical position (baseline and descenders) is preserved.

`tests/fixtures.py`:
- `filled_page(page: int, font_path="C:/Windows/Fonts/arial.ttf") -> np.ndarray` draws each character inside its box on `render_page(page)`, sitting on the baseline.
- `phone_photo(page_bgr, rotate: int = 0) -> np.ndarray` applies a perspective warp plus a shadow gradient, Gaussian blur and `np.rot90(rotate)`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_extract_from_skewed_photo():
    photo = phone_photo(filled_page(2))
    page, gray = warp_page(photo)
    assert page == 2
    glyphs = extract_glyphs(gray)
    assert set(glyphs) == set(CHARS)
    assert all("empty" not in flags for _, flags in glyphs.values())

def test_rotated_photo_still_works():
    page, gray = warp_page(phone_photo(filled_page(0), rotate=1))
    assert page == 0 and "empty" not in extract_glyphs(gray)["g"][1]

def test_descender_sits_lower_than_x():
    g = extract_glyphs(warp_page(phone_photo(filled_page(0)))[1])
    bottom = lambda m: np.nonzero(m.any(axis=1))[0].max()
    assert bottom(g["g"][0]) > bottom(g["x"][0])

def test_missing_marker_message():
    photo = filled_page(0)
    photo[-500:, :500] = 255  # wipe bottom-left marker + one more corner
    photo[:500, -500:] = 255
    with pytest.raises(ExtractError, match="corner marker"):
        warp_page(photo)

def test_empty_box_flagged():
    gray = cv2.cvtColor(np.array(render_page(0)), cv2.COLOR_RGB2GRAY)
    assert "empty" in extract_glyphs(gray)["A"][1]

def test_undecodable_upload():
    with pytest.raises(ExtractError):
        load_image(b"not an image")
```

- [ ] **Step 2:** Run `pytest tests/test_extract.py -v`. Expect FAIL.
- [ ] **Step 3:** Implement `openfont/extract.py` and `tests/fixtures.py`.
- [ ] **Step 4:** Run `pytest tests/test_extract.py -v`. Expect PASS.
- [ ] **Step 5:** Commit with message `feat: marker-based page warp and glyph extraction`.

### Task 4: Tracing bitmaps to outlines

**Files:**
- Create: `openfont/trace.py`, `tests/test_trace.py`

**Interfaces:**
- Produces: `trace(mask: np.ndarray) -> list[list[tuple[float,float]]]`. It returns closed contours in font units, mapping the crop's height to 1000 units with `y = (0.70 - py/h) * 1000`. Outer contours are clockwise and holes counter-clockwise, in y-up coordinates (TrueType convention).

Algorithm:
1. Smooth the mask with a Gaussian blur (σ ≈ 1.5 px) and re-threshold it at 128.
2. Run `cv2.findContours(RETR_CCOMP, CHAIN_APPROX_NONE)`, then `cv2.approxPolyDP(eps=1.0)`.
3. Drop contours with area under 20 px².
4. Map the points to font units and fix orientation with the signed area. Outers must have negative shoelace area in y-up coordinates (clockwise).

- [ ] **Step 1: Write the failing tests.**

```python
def ring_mask():
    m = np.zeros((200, 200), np.uint8)
    cv2.circle(m, (100, 100), 60, 255, -1); cv2.circle(m, (100, 100), 30, 0, -1)
    return m

def test_ring_has_outer_and_hole_with_opposite_winding():
    cs = trace(ring_mask())
    assert len(cs) == 2
    areas = sorted(signed_area(c) for c in cs)
    assert areas[0] < 0 < areas[1] and abs(areas[0]) > abs(areas[1])

def test_baseline_mapping():
    m = np.zeros((200, 100), np.uint8); m[100:140, 20:80] = 255  # bottom edge at 0.70*200
    ys = [y for c in trace(m) for _, y in c]
    assert abs(min(ys)) < 15 and max(ys) == pytest.approx(200, abs=15)
```

Here `signed_area` is a tiny shoelace helper inside the test file.

- [ ] **Step 2:** Run `pytest tests/test_trace.py -v`. Expect FAIL.
- [ ] **Step 3:** Implement `openfont/trace.py`.
- [ ] **Step 4:** Run `pytest tests/test_trace.py -v`. Expect PASS.
- [ ] **Step 5:** Commit with message `feat: contour tracing to font units`.

### Task 5: Font build with cycling alternates

**Files:**
- Create: `openfont/fontbuild.py`, `tests/test_fontbuild.py`

**Interfaces:**
- Consumes: `CHARS`, `VARIANTS`, `glyph_name`, `trace`.
- Produces:
  - `build_font(glyphs: dict[tuple[str,int], np.ndarray], family: str, out_path: str) -> None`. The input maps `(char, variant)` to an ink mask; missing keys are allowed.
  - `PUA_BASE = 0xE000`: alternate `k` of `CHARS[i]` maps to `PUA_BASE + i*2 + (k-1)` in the cmap, so the notes renderer can address alternates through Pillow.

Decisions:
- Draw each contour with `TTGlyphPen` as a smooth closed all-off-curve quadratic: `pen.qCurveTo(*pts, None)`. This gives a smooth B-spline-like shape from the polygon points.
- Horizontal placement: shift the contours so ink `xMin = 40`, and set advance = ink width + 80. `space` gets advance 300. `.notdef` is an empty box.
- If a character is missing some versions, those versions copy the first available version's outlines. A character with no version is omitted everywhere (cmap, classes).
- Set the name table family to `family` and style to `Regular`. Run `setupOS2` with `sTypoAscender=700`, `sTypoDescender=-300`, `usWinAscent=900`, `usWinDescent=300`.
- `calt` is compiled with `fontTools.feaLib.builder.addOpenTypeFeaturesFromString`. Classes `@V0`, `@V1` and `@V2` list the present characters in the same order. There is one lookup:

```
feature calt {
  sub @V0 @V0' by @V1;
  sub @V1 @V0' by @V2;
} calt;
```

A single chaining lookup processes left to right, and its backtrack context sees glyphs it has already substituted. So a run cycles V0, V1, V2, V0, …, and a space resets it.

- [ ] **Step 1: Write the failing tests.** They use masks from `filled_page` plus `extract_glyphs` (Task 3 fixtures) to build realistic input.

```python
def test_font_has_all_glyphs_and_loads(tmp_path, sample_glyphs):
    out = tmp_path / "Me.ttf"
    build_font(sample_glyphs, "Me Hand", str(out))
    f = TTFont(out)
    order = set(f.getGlyphOrder())
    assert {"a", "a.alt1", "a.alt2", "period.alt2", "space"} <= order
    assert f["cmap"].getBestCmap()[ord("a")] == "a"
    assert f["name"].getDebugName(1) == "Me Hand"
    assert "calt" in [fr.FeatureTag for fr in f["GSUB"].table.FeatureList.FeatureRecord]
    ImageFont.truetype(str(out), 40)  # Pillow/FreeType accepts it

def test_missing_variant_copies_and_missing_char_omitted(tmp_path, sample_glyphs):
    partial = {k: v for k, v in sample_glyphs.items() if k[1] == 0 and k[0] != "Q"}
    build_font(partial, "P", str(tmp_path / "p.ttf"))
    f = TTFont(tmp_path / "p.ttf")
    assert "a.alt2" in f.getGlyphOrder() and ord("Q") not in f["cmap"].getBestCmap()

def test_pua_maps_alternates(tmp_path, sample_glyphs):
    build_font(sample_glyphs, "X", str(tmp_path / "x.ttf"))
    cmap = TTFont(tmp_path / "x.ttf")["cmap"].getBestCmap()
    i = CHARS.index("a")
    assert cmap[PUA_BASE + i * 2] == "a.alt1" and cmap[PUA_BASE + i * 2 + 1] == "a.alt2"
```

`sample_glyphs` is a session-scoped fixture in `tests/conftest.py`. It contains all 3 pages extracted from `filled_page`.

- [ ] **Step 2:** Run `pytest tests/test_fontbuild.py -v`. Expect FAIL.
- [ ] **Step 3:** Implement `openfont/fontbuild.py`.
- [ ] **Step 4:** Run `pytest tests/test_fontbuild.py -v`. Expect PASS.
- [ ] **Step 5:** Commit with message `feat: TTF build with cycling contextual alternates`.

### Task 6: Notes renderer

**Files:**
- Create: `openfont/notes.py`, `tests/test_notes.py`

**Interfaces:**
- Consumes: `CHARS`, `PUA_BASE` and a built `.ttf` path.
- Produces:
  - `render_notes(font_path, text, *, size=48, color="#1a2a6c", paper="A4", lined=True, seed=None) -> list[PIL.Image.Image]`. Pages are 200 dpi RGB: A4 is 1654×2339 and Letter is 1700×2200.
  - `save_pdf(pages, path_or_buf) -> None`: Pillow `save_all`.

Decisions:
- Margins are 120 px and line height is 1.6×size. With `lined=True`, it draws pale blue rules at each baseline.
- Per character, pick a random enabled version: the codepoint itself, or its PUA codepoint if the cmap has it. Draw it alone on a transparent tile.
- Jitter per character: rotate ±2°, scale ±3%, baseline offset ±2% of size, extra advance ±3% of size.
- Line drift: per-line baseline slope ±0.3°.
- Word-wrap on spaces. A single word wider than the line is broken by character. `\n` forces a line break. Characters missing from the cmap are dropped, and tabs become 4 spaces.
- Flow onto new pages as needed.

- [ ] **Step 1: Write the failing tests.**

```python
def test_renders_ink_and_is_deterministic(built_font):
    a = render_notes(built_font, "Hello world", seed=1)
    b = render_notes(built_font, "Hello world", seed=1)
    assert len(a) == 1 and a[0].size == (1654, 2339)
    assert np.array_equal(np.array(a[0]), np.array(b[0]))
    assert (np.array(a[0].convert("L")) < 100).sum() > 500   # ink present

def test_repeated_letters_differ(built_font):
    img = np.array(render_notes(built_font, "eeeeee", size=80, seed=3, lined=False)[0].convert("L"))
    cols = np.nonzero((img < 128).any(axis=0))[0]
    # split into per-glyph blobs and assert not all pixel-identical
    ...

def test_awkward_text(built_font):
    pages = render_notes(built_font, "café 😀\ttab\n\n" + "x" * 400, seed=0)
    assert len(pages) >= 1   # no crash; long word wraps

def test_overflow_makes_more_pages_and_pdf(built_font, tmp_path):
    pages = render_notes(built_font, "word " * 2000, seed=0)
    assert len(pages) > 1
    save_pdf(pages, tmp_path / "n.pdf")
    assert (tmp_path / "n.pdf").stat().st_size > 0
```

`built_font` is a session fixture in `conftest.py` that runs `build_font(sample_glyphs, ...)`. For `test_repeated_letters_differ`, label the ink columns with `scipy`-free connected components (`cv2.connectedComponents` on the cropped row). Then assert that at least two blobs differ in shape after cropping to their bboxes.

- [ ] **Step 2:** Run `pytest tests/test_notes.py -v`. Expect FAIL.
- [ ] **Step 3:** Implement `openfont/notes.py`.
- [ ] **Step 4:** Run `pytest tests/test_notes.py -v`. Expect PASS. Save one PNG and look at it.
- [ ] **Step 5:** Commit with message `feat: handwritten notes renderer`.

### Task 7: Store + Flask app + UI

**Files:**
- Create: `openfont/store.py`, `app.py`, `static/index.html`, `tests/test_app.py`, `README.md` (how to run, and the Word "Use Contextual Alternates" note)

**Interfaces:**
- Consumes: everything above.
- Produces (`store.py`):
  - `class Store(root: Path)`
  - `.save_upload(page, bytes)`
  - `.upload(page) -> bytes | None`
  - `.save_glyphs(page, dict)`: writes `glyphs/{file_stem}.png` and `glyphs/{file_stem}.json` (flags).
  - `.glyphs() -> dict[(char,variant), mask]`: enabled only.
  - `.listing() -> list[dict]`: `{char, variant, stem, flags, enabled}`.
  - `.settings` / `.save_settings(d)`: `data/project.json` with `{"family": "My Handwriting", "threshold": {"0":0,"1":0,"2":0}, "disabled": ["0061_v1", ...]}`.
- Produces (`app.py`): `create_app(data_dir: Path) -> Flask`. `__main__` runs on `127.0.0.1:5000` and opens the browser with `webbrowser.open`.

Routes:

| Method | Path | Behavior |
|---|---|---|
| GET | `/` | `static/index.html` |
| GET | `/template.pdf` | generated on the fly |
| POST | `/upload` | multipart `file`. Load, warp and extract with the page's threshold, then store. Returns `{page, flagged: [...]}`. On `ExtractError` it returns 400 `{error: msg}`. |
| POST | `/page/<int:n>/threshold` | `{offset:int}`. Re-extract from the stored upload. |
| GET | `/glyphs` | `store.listing()` |
| GET | `/glyph/<stem>.png` | preview image (ink black on white) |
| POST | `/settings` | `{family?, disabled?}` |
| POST | `/build` | `build_font(store.glyphs(), family, data/build/<family>.ttf)`. Returns 400 if no glyphs. |
| GET | `/font.ttf` | download the last build as an attachment |
| POST | `/notes` | `{text, size, color, paper, lined, format: "png"|"pdf"}`. Returns `image/png` (page 1) or `application/pdf`. Returns 400 if no font has been built. |

UI (`index.html`, vanilla JS, no build step) has 4 stacked sections:
1. Download the template.
2. Upload a drop zone that accepts multiple files and shows per-file results and errors.
3. Review grid: rows are characters, columns are versions 1–3. Flagged cells have a red outline. Clicking a cell toggles it disabled. Each page has a threshold slider.
4. A font-name input and a "Build font" button that downloads `.ttf`, followed by the Word tip. Below that, a textarea with options and a live PNG preview (debounced 500 ms), plus "Download PDF" and "Download PNG" buttons.

Load the `frontend-design` skill before writing `index.html`.

- [ ] **Step 1: Write the failing tests.** They use the Flask `test_client` and the `tmp_path` data dir.

```python
def test_full_flow(client):
    for p in range(3):
        ok, buf = cv2.imencode(".jpg", phone_photo(filled_page(p)))
        r = client.post("/upload", data={"file": (io.BytesIO(buf.tobytes()), f"p{p}.jpg")})
        assert r.status_code == 200 and r.json["page"] == p
    assert len(client.get("/glyphs").json) == len(CHARS) * 3
    assert client.post("/build").status_code == 200
    assert client.get("/font.ttf").data[:4] == b"\x00\x01\x00\x00"
    r = client.post("/notes", json={"text": "hi", "format": "pdf"})
    assert r.mimetype == "application/pdf"

def test_upper_and_lower_stored_separately(client):
    ...upload page 0...
    stems = {g["stem"] for g in client.get("/glyphs").json if g["char"] in "Aa"}
    assert len(stems) == 2

def test_bad_upload_is_400_with_message(client):
    r = client.post("/upload", data={"file": (io.BytesIO(b"junk"), "x.heic")})
    assert r.status_code == 400 and "JPG" in r.json["error"]

def test_disable_variant_respected(client):
    ...upload page 0, POST /settings {"disabled": ["0061_v0"]}...
    assert not any(g["enabled"] for g in client.get("/glyphs").json if g["stem"] == "0061_v0")

def test_notes_before_build_is_400(client):
    assert client.post("/notes", json={"text": "hi"}).status_code == 400
```

- [ ] **Step 2:** Run `pytest tests/test_app.py -v`. Expect FAIL.
- [ ] **Step 3:** Implement `store.py` and `app.py`.
- [ ] **Step 4:** Run `pytest -v` (the whole suite). Expect all PASS.
- [ ] **Step 5:** Write `static/index.html` and `README.md`.
- [ ] **Step 6:** Manual check. Run `python app.py`. In the browser, download the template, upload 3 synthetic photos saved from fixtures, review, build, install the `.ttf` on Windows, and render a PDF note.
- [ ] **Step 7:** Commit with message `feat: local web app for handwriting font workflow`.
