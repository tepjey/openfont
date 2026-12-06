"""Hybrid Font Finder: AI Vision (when configured) with local OpenCV feature-matching fallback."""
import base64
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request

import cv2
import numpy as np

# Curated Google Fonts catalog with normalized visual feature vectors (0..1):
# weight, slant, contrast, mono, serif, handwriting, width
GOOGLE_FONTS = [
    {"name": "Inter", "category": "Sans", "v": (0.42, 0.05, 0.12, 0.15, 0.05, 0.05, 0.55)},
    {"name": "Roboto", "category": "Sans", "v": (0.44, 0.05, 0.14, 0.15, 0.05, 0.05, 0.50)},
    {"name": "Plus Jakarta Sans", "category": "Sans", "v": (0.45, 0.05, 0.15, 0.10, 0.05, 0.05, 0.60)},
    {"name": "Montserrat", "category": "Sans", "v": (0.50, 0.05, 0.10, 0.10, 0.05, 0.05, 0.72)},
    {"name": "Poppins", "category": "Sans", "v": (0.48, 0.05, 0.08, 0.12, 0.05, 0.05, 0.64)},
    {"name": "Open Sans", "category": "Sans", "v": (0.40, 0.05, 0.16, 0.15, 0.05, 0.08, 0.54)},
    {"name": "Oswald", "category": "Sans", "v": (0.62, 0.05, 0.14, 0.25, 0.05, 0.05, 0.28)},
    {"name": "Playfair Display", "category": "Serif", "v": (0.52, 0.08, 0.85, 0.08, 0.95, 0.08, 0.58)},
    {"name": "Merriweather", "category": "Serif", "v": (0.54, 0.06, 0.55, 0.10, 0.90, 0.05, 0.60)},
    {"name": "Lora", "category": "Serif", "v": (0.44, 0.08, 0.62, 0.10, 0.88, 0.10, 0.55)},
    {"name": "Fraunces", "category": "Serif", "v": (0.60, 0.10, 0.78, 0.08, 0.85, 0.15, 0.62)},
    {"name": "EB Garamond", "category": "Serif", "v": (0.36, 0.10, 0.68, 0.10, 0.92, 0.12, 0.50)},
    {"name": "JetBrains Mono", "category": "Mono", "v": (0.44, 0.05, 0.10, 0.95, 0.08, 0.05, 0.58)},
    {"name": "Fira Code", "category": "Mono", "v": (0.42, 0.05, 0.12, 0.94, 0.08, 0.05, 0.56)},
    {"name": "Space Mono", "category": "Mono", "v": (0.48, 0.05, 0.18, 0.92, 0.15, 0.08, 0.62)},
    {"name": "Caveat", "category": "Handwriting", "v": (0.38, 0.42, 0.35, 0.10, 0.08, 0.95, 0.48)},
    {"name": "Patrick Hand", "category": "Handwriting", "v": (0.42, 0.15, 0.18, 0.18, 0.05, 0.86, 0.46)},
    {"name": "Indie Flower", "category": "Handwriting", "v": (0.36, 0.18, 0.16, 0.15, 0.05, 0.90, 0.54)},
    {"name": "Pacifico", "category": "Handwriting", "v": (0.64, 0.55, 0.45, 0.05, 0.08, 0.92, 0.66)},
    {"name": "Dancing Script", "category": "Handwriting", "v": (0.44, 0.60, 0.52, 0.05, 0.10, 0.94, 0.56)},
    {"name": "Bebas Neue", "category": "Display", "v": (0.68, 0.05, 0.10, 0.25, 0.05, 0.05, 0.30)},
    {"name": "Bangers", "category": "Display", "v": (0.78, 0.35, 0.30, 0.10, 0.05, 0.55, 0.58)},
    {"name": "Space Grotesk", "category": "Display", "v": (0.50, 0.05, 0.22, 0.18, 0.08, 0.08, 0.64)},
]

_WEIGHTS = (1.2, 1.3, 1.4, 1.6, 1.6, 1.5, 0.9)


def _google_font_url(name: str) -> str:
    return f"https://fonts.google.com/specimen/{urllib.parse.quote_plus(name)}"


def extract_image_features(image_bytes: bytes) -> dict:
    """Analyze a text/font sample image with OpenCV and return normalized visual traits."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    gray = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError("Could not decode image. Upload a valid PNG, JPG, or WEBP file.")

    h, w = gray.shape
    scale = min(1.0, 900.0 / max(h, w))
    if scale < 1.0:
        gray = cv2.resize(gray, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

    # Normalize polarity so ink is 255 on 0 background
    border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    if float(np.median(border)) < 127.0:
        gray = 255 - gray

    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(binary)

    boxes = []
    for i in range(1, num_labels):
        bx, by, bw, bh, area = stats[i]
        if bh >= 8 and bw >= 2 and area >= 12 and bh < gray.shape[0] * 0.85:
            boxes.append((bx, by, bw, bh, area))

    if not boxes:
        raise ValueError("No clear text shapes detected in this image. Try a sharper, higher-contrast crop.")

    heights = np.array([b[3] for b in boxes], dtype=np.float32)
    widths = np.array([b[2] for b in boxes], dtype=np.float32)
    med_h = float(np.median(heights))

    # Stroke thickness & contrast via distance transform
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 3)
    ink_dists = dist[binary > 0]
    med_r = float(np.median(ink_dists)) if len(ink_dists) else 1.5
    p85_r = float(np.percentile(ink_dists, 85)) if len(ink_dists) else med_r
    p25_r = float(np.percentile(ink_dists, 25)) if len(ink_dists) else med_r

    weight = min(1.0, max(0.05, (med_r * 2.0) / max(8.0, med_h * 0.28)))
    contrast = min(1.0, max(0.0, (p85_r - p25_r) / max(0.8, med_r * 1.4)))

    # Monospace uniformity
    w_cv = float(np.std(widths) / max(1.0, np.mean(widths)))
    mono = min(1.0, max(0.0, 1.0 - (w_cv - 0.14) / 0.45))

    # Slant & serif/terminal density across glyph boxes
    slants = []
    serif_scores = []
    for bx, by, bw, bh, _ in boxes[:80]:
        if bh < max(10.0, med_h * 0.5):
            continue
        roi = binary[by:by + bh, bx:bx + bw]
        top = roi[:max(1, bh // 3), :]
        bot = roi[bh - max(1, bh // 3):, :]
        top_xs = np.nonzero(top)[1]
        bot_xs = np.nonzero(bot)[1]
        if len(top_xs) and len(bot_xs):
            slants.append((float(np.mean(top_xs)) - float(np.mean(bot_xs))) / max(4.0, float(bh)))

        band = max(2, bh // 6)
        mid = roi[bh // 3: (2 * bh) // 3, :]
        edge_cov = (float(np.mean(roi[:band, :] > 0)) + float(np.mean(roi[-band:, :] > 0))) * 0.5
        mid_cov = float(np.mean(mid > 0)) if mid.size else 0.1
        serif_scores.append(max(0.0, edge_cov - mid_cov * 0.85))

    med_slant = float(np.median(slants)) if slants else 0.0
    slant = min(1.0, max(0.0, abs(med_slant) / 0.28))
    serif = min(1.0, max(0.0, (float(np.mean(serif_scores)) if serif_scores else 0.0) * 3.2))

    # Handwriting indicator: organic slant + baseline/height variance
    h_cv = float(np.std(heights) / max(1.0, med_h))
    handwriting = min(1.0, max(0.0, slant * 0.55 + min(1.0, h_cv * 1.3) * 0.45))
    width_ratio = min(1.0, max(0.1, float(np.median(widths / np.maximum(1.0, heights))) / 1.05))

    return {
        "weight": round(weight, 3),
        "slant": round(slant, 3),
        "contrast": round(contrast, 3),
        "mono": round(mono, 3),
        "serif": round(serif, 3),
        "handwriting": round(handwriting, 3),
        "width": round(width_ratio, 3),
    }


def match_google_fonts(features: dict, top_k: int = 3) -> list[dict]:
    """Rank Google Fonts against extracted OpenCV features and return top matches with accuracy %."""
    vec = (
        features["weight"],
        features["slant"],
        features["contrast"],
        features["mono"],
        features["serif"],
        features["handwriting"],
        features["width"],
    )
    max_dist = math.sqrt(sum(_WEIGHTS))
    scored = []
    for font in GOOGLE_FONTS:
        dist = math.sqrt(sum(w * (a - b) ** 2 for w, a, b in zip(_WEIGHTS, vec, font["v"])))
        sim = max(0.52, min(0.98, 1.0 - (dist / (max_dist * 0.72))))
        accuracy = round(sim * 100)
        traits = []
        if font["category"] == "Serif":
            traits.append("serif terminals")
        elif font["category"] == "Mono":
            traits.append("fixed-width spacing")
        elif font["category"] == "Handwriting":
            traits.append("organic handwritten flow")
        else:
            traits.append("clean geometric proportions")
        if font["v"][0] >= 0.58:
            traits.append("bold stroke weight")
        elif font["v"][0] <= 0.40:
            traits.append("light stroke weight")
        if font["v"][1] >= 0.30:
            traits.append("slanted posture")
        scored.append({
            "name": font["name"],
            "category": font["category"],
            "accuracy": accuracy,
            "license": "SIL OFL 1.1",
            "url": _google_font_url(font["name"]),
            "reason": f"Matches {', '.join(traits)}.",
        })
    scored.sort(key=lambda x: (-x["accuracy"], x["name"]))
    return scored[:top_k]


def _parse_json_obj(raw: str) -> dict | None:
    m = raw.strip()
    if "```" in m:
        m = m.split("```")[1]
        m = m.removeprefix("json")
    start, end = m.find("{"), m.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(m[start:end + 1])
    except json.JSONDecodeError:
        return None


def _try_ai_vision(image_bytes: bytes, provider: str, config: dict) -> list[dict] | None:
    """Ask configured Vision LLM for top 3 Google Font matches; return None on any failure."""
    if provider not in {"gemini", "openai", "ollama"}:
        return None
    b64 = base64.b64encode(image_bytes).decode("ascii")
    prompt = (
        "Identify the typeface in this image and suggest the 3 closest free Google Fonts. "
        "Return ONLY valid JSON: "
        '{"matches":[{"name":"Font Name","category":"Sans|Serif|Mono|Handwriting|Display",'
        '"accuracy":90,"reason":"short 6-10 word reason"}]}'
    )
    try:
        if provider == "gemini":
            key = (config.get("api_key") or os.environ.get("GEMINI_API_KEY", "")).strip()
            if not key:
                return None
            model = (config.get("model") or "gemini-2.5-flash").strip()
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            body = {
                "contents": [{
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                    ],
                }],
                "generationConfig": {"temperature": 0.2},
            }
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        elif provider == "openai":
            key = (config.get("api_key") or os.environ.get("OPENAI_API_KEY", "")).strip()
            if not key:
                return None
            base = (config.get("base_url") or "https://api.openai.com/v1").rstrip("/")
            model = (config.get("model") or "gpt-4o-mini").strip()
            body = {
                "model": model,
                "temperature": 0.2,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                }],
            }
            req = urllib.request.Request(
                f"{base}/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
            text = data["choices"][0]["message"]["content"]
        else:
            base = (config.get("base_url") or os.environ.get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
            model = (config.get("model") or "llava").strip()
            body = {"model": model, "prompt": prompt, "images": [b64], "stream": False}
            req = urllib.request.Request(f"{base}/api/generate", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                text = json.loads(resp.read().decode()).get("response", "")

        parsed = _parse_json_obj(text)
        items = parsed.get("matches") if isinstance(parsed, dict) else None
        if not isinstance(items, list) or not items:
            return None
        out = []
        for item in items[:3]:
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            acc = max(50, min(99, int(item.get("accuracy", 85))))
            out.append({
                "name": name,
                "category": str(item.get("category", "Sans")).strip() or "Sans",
                "accuracy": acc,
                "license": "SIL OFL 1.1",
                "url": _google_font_url(name),
                "reason": str(item.get("reason", "AI visual match.")).strip(),
            })
        return out or None
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, IndexError, ValueError, TimeoutError, OSError):
        return None


def find_similar_fonts(image_bytes: bytes, provider: str = "procedural", config: dict | None = None) -> dict:
    """Detect font traits from image_bytes and return top 3 Google Font matches with accuracy %."""
    features = extract_image_features(image_bytes)
    ai_matches = _try_ai_vision(image_bytes, provider, config or {})
    if ai_matches:
        return {"method": "ai_vision", "traits": features, "matches": ai_matches}
    return {"method": "opencv", "traits": features, "matches": match_google_fonts(features, top_k=3)}
