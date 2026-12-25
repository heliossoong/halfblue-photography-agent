"""Presentation-only helpers for the approved D interface, assisted by Codex.

No business service, user photograph or API credential is loaded here.
"""
from __future__ import annotations

from html import escape
from json import dumps
from pathlib import Path
import re

import streamlit as st
from streamlit.components import v2

_UI = Path(__file__).resolve().parents[2] / "ui"
_enhance_composer = v2.component(
    "photography_planning_composer", isolate_styles=False,
    js=(_UI / "planning_composer.js").read_text(encoding="utf-8"),
)
_PLANNING_GUIDES = {
    "quick": (
        "今天想拍点什么？",
        "想留住哪个瞬间？",
        "这次想拍什么画面？",
        "想拍出什么感觉？",
    ),
    "learning": (
        "今天想试什么拍法？",
        "想试试逆光吗？",
        "想换个角度拍吗？",
        "有没有想再拍一次的？",
    ),
}

_URL = re.compile(r"(https?://[^\s<>]+)")
_MIDDLE_DOT = re.compile(r"[^\S\r\n]*·[^\S\r\n]*")


def spaced_middle_dot(text: str) -> str:
    """Normalize display punctuation while leaving link destinations intact."""
    parts = _URL.split(text)
    parts[::2] = [_MIDDLE_DOT.sub(" · ", section) for section in parts[::2]]
    return "".join(parts)


def inject_styles(root: Path) -> None:
    # Keep the shared styles stable so Streamlit can cache them across view changes.
    css = "\n".join((root / "ui" / name).read_text(encoding="utf-8") for name in ("styles.css", "gear.css"))
    st.html(f'<style id="halfblue-shared-styles">{css}</style>')


def planning_intro(response_mode: str, conversation: int) -> None:
    mode = "learning" if response_mode == "学习模式" else "quick"
    guides = _PLANNING_GUIDES[mode]
    st.html(
        f'<div class="planning-intro" data-guide-mode="{mode}" data-guide-turn="{conversation}" '
        f'data-guides="{escape(dumps(guides, ensure_ascii=False), quote=True)}">'
        f'<h1>{escape(guides[0])}</h1></div>',
    )


def enhance_planning_composer() -> None:
    """Sync welcome text, text entry, mode focus, and native popover motion."""
    _enhance_composer(key="planning_composer_enhancer")


def brand() -> None:
    st.html(
        '<div class="photo-brand" aria-hidden="true">'
        '<span class="photo-wordmark" aria-hidden="true">'
        'Hal<span class="photo-brand-letter">ƒ</span>Blue</span></div>',
    )


def heading(title: str, subtitle: str = "") -> None:
    st.markdown(
        f'<div class="results-heading"><h1>{escape(title)}</h1>'
        f'<p>{escape(subtitle)}</p></div>', unsafe_allow_html=True,
    )


def plan_items(title: str, items: tuple[str, ...]) -> None:
    rows = "".join(f"<li>{escape(spaced_middle_dot(item))}</li>" for item in items)
    st.markdown(
        f'<div class="plan-items"><h4>{escape(title)}</h4>'
        f'<ol class="plan-steps" role="list">{rows}</ol></div>',
        unsafe_allow_html=True,
    )
