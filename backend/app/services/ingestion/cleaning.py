"""Text normalization shared by PDF and TXT extraction."""

from __future__ import annotations

import re
import unicodedata

_MULTI_SPACE = re.compile(r"[ \t]+")
_SPACE_AROUND_NEWLINE = re.compile(r" *\n *")
_MULTI_NEWLINE = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Normalize whitespace and remove malformed control characters.

    The function is deliberately conservative: it does not summarize, rewrite,
    or strip punctuation. It only removes characters that cannot be embedded
    or displayed reliably.
    """
    if not text:
        return ""

    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n\n")

    cleaned_chars: list[str] = []
    for char in text:
        if char in {"\n", "\t"}:
            cleaned_chars.append(char)
            continue

        category = unicodedata.category(char)
        if category == "Cf":
            # Zero-width spaces, BOMs, soft hyphens, etc.
            continue
        if category in {"Cc", "Cs"}:
            cleaned_chars.append(" ")
            continue
        cleaned_chars.append(char)

    text = "".join(cleaned_chars)
    text = _MULTI_SPACE.sub(" ", text)
    text = _SPACE_AROUND_NEWLINE.sub("\n", text)
    text = _MULTI_NEWLINE.sub("\n\n", text)
    return text.strip()
