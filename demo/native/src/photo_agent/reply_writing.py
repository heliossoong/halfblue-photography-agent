"""Shared reader-facing language rules for Halfblue's local and model answers."""
from html import escape
import re

from .models import RESPONSE_TONES

DEFAULT_TONE = RESPONSE_TONES[0]
_EMPHASIS = re.compile(r"\*\*([^\n*]+?)\*\*")


def reply_emphasis(text, *, multiple_emphasis=False):
    """Only paired emphasis is markup. Quotes, OCR, links and HTML stay literal."""
    plain = _EMPHASIS.sub(r"\1", text)
    fragments = []
    start = 0
    for index, mark in enumerate(_EMPHASIS.finditer(text)):
        fragments.append(escape(text[start:mark.start()]))
        words = escape(mark[1])
        emphasize = (multiple_emphasis or index == 0) and len(mark[1]) <= 48
        fragments.append(f"<strong>{words}</strong>" if emphasize else words)
        start = mark.end()
    fragments.append(escape(text[start:]))
    return plain, "".join(fragments).replace("\n", "<br>")
