"""Presentation hooks for the landing page and conversation layout."""

from html import escape
from pathlib import Path

import streamlit as st
from streamlit.components import v2

from .chat_store import set_message_rating


_UI = Path(__file__).resolve().parents[2] / "ui"
PUBLIC_RELEASE = "offline-replay"
_enhance_chat = v2.component(
    "halfblue_planning_chat", isolate_styles=False,
    js=(_UI / "planning_chat.js").read_text(encoding="utf-8"),
)


NAVIGATION_KEY = "chat_layout_enhancer"


def inject_chat_layout(on_navigation_change) -> None:
    """Install the layout on home, thread, and other top-level views."""
    st.html(_UI / "planning_chat.css")
    def rate_reply() -> None:
        set_message_rating(st.session_state.get(NAVIGATION_KEY, {}).get("rating"))

    _enhance_chat(key=NAVIGATION_KEY, on_navigation_change=on_navigation_change, on_rating_change=rate_reply)


def commit_view(
    view: str, page: str, conversation_id: str, turn_count: int,
    *, home_visit: int, history_expanded: bool, navigation_id: int, fresh_replies: tuple[str, ...] = (),
    entering_from_home: bool = False,
) -> None:
    """Switch visibility and chat layout together after the target widgets have been sent."""
    views = {"plan": "planning_page", "field": "field_view", "gear": "gear_view"}
    hidden = ",".join(f".st-key-{key}" for name, key in views.items() if name != view)
    background = "--photo-planning-background" if view == "plan" else "--photo-planning-top-background"
    st.html(
        f'<style id="halfblue-chat-state" data-view="{escape(view, quote=True)}" '
        f'data-navigation-id="{navigation_id}" data-public-release="{PUBLIC_RELEASE}" '
        f'data-chat-page="{escape(page, quote=True)}" '
        f'data-chat-id="{escape(str(conversation_id), quote=True)}" data-chat-turns="{int(turn_count)}" '
        f'data-fresh-replies="{escape(" ".join(fresh_replies), quote=True)}" '
        f'data-entering-from-home="{str(entering_from_home).lower()}" '
        f'data-home-visit="{home_visit}" '
        f'data-history-expanded="{str(history_expanded).lower()}">'
        f':root:not([data-photo-preview-view]) .stApp '
        f':is({hidden}, [data-testid="stLayoutWrapper"]:has(> :is({hidden})))'
        '{display:none!important}'
        f":root:not([data-photo-preview-view]) .stApp{{--photo-page-background:var({background})}}</style>",
    )
