"""Timestamps and accessible message controls for the planning conversation."""
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import streamlit as st

from .chat_store import message_key


_SHENZHEN = ZoneInfo("Asia/Shanghai")


def _icon(name: str, css_class: str = "") -> str:
    return f'<span class="chat-tool-icon {css_class}" data-chat-icon="{name}" aria-hidden="true"></span>'


def _rating_icons(*names: str, toolbar: bool = False) -> str:
    classes = "chat-rating-icon-stack chat-tool-surface" if toolbar else "chat-rating-icon-stack"
    return f'<span class="{classes}" aria-hidden="true">' + "".join(map(_icon, names)) + "</span>"


def _message_time(message):
    raw = message.get("created_at")
    if not isinstance(raw, str):
        return ""
    try:
        timestamp = datetime.fromisoformat(raw)
        if timestamp.tzinfo is None:
            return ""
        local = timestamp.astimezone(_SHENZHEN)
    except (ValueError, OverflowError):
        return ""
    return (f'<time class="chat-message-time" datetime="{timestamp.isoformat()}" '
            f'title="{local:%Y-%m-%d %H:%M:%S}">{local:%H:%M}</time>')


def render_message_tools(chat_id: str, index: int, message: dict, text: str) -> None:
    if message.get("kind") == "working":
        return
    role = message["role"]
    tools = []
    if text.strip():
        label = "复制消息" if role == "user" else "复制回答"
        tools.append(f'<button type="button" data-chat-action="copy" aria-label="{label}" title="{label}">'
                     '<span class="chat-tool-surface" aria-hidden="true">'
                     + _icon("copy", "chat-copy-default") + _icon("check", "chat-copy-success")
                     + '</span></button>')
    rating = message.get("rating", "")
    if rating not in ("up", "down"):
        rating = ""
    if role == "assistant":
        menu_id = f'chat-rating-{escape(chat_id, quote=True)}-{index}'
        label = {"up": "已评为有帮助，修改反馈", "down": "已评为没帮助，修改反馈"}.get(rating, "评价回答")
        trigger = (f'<button type="button" data-chat-action="feedback" aria-label="{label}" title="{label}" '
                   f'aria-controls="{menu_id}" aria-expanded="false" data-rating-view="{rating or "both"}">'
                   + _rating_icons("feedback", "up-filled", "down-filled", toolbar=True) + '</button>')
        options = []
        for value, option in (("up", "有帮助"), ("down", "没帮助")):
            pressed = str(rating == value).lower()
            options.append(f'<button type="button" data-chat-action="rate-{value}" aria-label="{option}" '
                           f'title="{option}" aria-pressed="{pressed}">{_rating_icons(value, value + "-filled")}</button>')
        tools.append(f'<span class="chat-rating-wrap">{trigger}<span class="chat-rating-menu" id="{menu_id}" '
                     f'role="group" aria-label="回答反馈" aria-hidden="true" inert>{"".join(options)}</span></span>')
    timestamp = _message_time(message)
    if not tools and not timestamp:
        return
    if role == "user":
        tools.insert(0, timestamp)
    else:
        tools.append(timestamp)
    st.html(
        f'<div class="chat-tools chat-tools-{role}" data-chat-id="{escape(chat_id, quote=True)}" '
        f'data-message-index="{index}" data-message-key="{escape(message_key(message, index), quote=True)}" '
        f'data-text="{escape(text, quote=True)}" data-rating="{escape(rating, quote=True)}">{"".join(tools)}'
        '<span class="chat-tools-status" role="status" aria-live="polite"></span></div>'
    )
