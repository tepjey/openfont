"""Character set and naming shared by every pipeline stage."""
import string

from fontTools.agl import UV2AGL

PUNCT = [".", ",", "!", "?", "'", '"', "-", "(", ")", ":", ";", "&", "@", "/", "#", "$", "%", "*", "+", "=", "_"]
CHARS = list(string.ascii_uppercase) + list(string.ascii_lowercase) + list(string.digits) + PUNCT
VARIANTS = 3


def glyph_name(ch: str, variant: int) -> str:
    base = UV2AGL.get(ord(ch), f"uni{ord(ch):04X}")
    return base if variant == 0 else f"{base}.alt{variant}"


def file_stem(ch: str, variant: int) -> str:
    # codepoint-based: Windows filenames are case-insensitive, so "A" and "a" would collide
    return f"{ord(ch):04X}_v{variant}"
