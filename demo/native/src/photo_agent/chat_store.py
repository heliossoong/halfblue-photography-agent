"""Manage the browser's conversation history and the selected conversation URL."""
from __future__ import annotations

from copy import deepcopy
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import streamlit as st
from streamlit.components import v2

from . import recording_history


_UI = Path(__file__).resolve().parents[2] / "ui"
_bridge = v2.component("halfblue_chat_store", js=(_UI / "chat_store.js").read_text(encoding="utf-8"))
_EXAMPLE_VERSION = "public-examples-v1"
RECORDING_TITLES = {recording_history.CAMPUS_ID: "港中大晚霞", recording_history.PARK_ID: "陌上花人像"}
@dataclass(frozen=True)
class ChatStore:
    ready: bool
    threads: dict[str, dict]
    route: str | None
    error: str
    pending: bool


def _project(state):
    rows = dict(state.get("_chat_store_rows", {}))
    route = state.get("_chat_store_route")
    for op in state.get("_chat_store_queue", []):
        chat_id = op["chat_id"]
        if op["kind"] == "save":
            rows[chat_id] = {"thread": op["thread"], "version": op["id"]}
        elif op["kind"] == "delete":
            rows.pop(chat_id, None)
            if route == chat_id:
                route = None
        elif op["kind"] == "clear":
            if any(key in rows and rows[key]["version"] != version for key, version in op["targets"].items()):
                continue
            for key in op["targets"]:
                rows.pop(key, None)
            if route in op["targets"]:
                route = None
        if op.get("open") or op["kind"] == "navigate":
            route = chat_id
    return rows, route


def _view(state):
    rows, route = _project(state)
    return ChatStore(ready=state.get("_chat_store_ready", False),
                     threads={key: row["thread"] for key, row in rows.items()}, route=route,
                     error=state.get("_chat_store_error", ""), pending=bool(state.get("_chat_store_queue")))


def _enqueue(kind, chat_id, **fields):
    state = st.session_state
    rows, route = _project(state)
    op = {"kind": kind, "chat_id": chat_id, "id": uuid4().hex, "from": route,
          "base": rows.get(chat_id, {}).get("version"), **fields}
    state["_chat_store_queue"] = [*state.get("_chat_store_queue", []), op]
    state.pop("_chat_store_error", None)
    return _view(state)


def save_chat(thread: dict, *, open_chat: bool = False) -> ChatStore:
    """Queue one explicit turn/edit. Copy the payload so later edits cannot change a pending write."""
    if not isinstance(thread.get("id"), str) or not thread["id"]:
        raise ValueError("对话缺少标识。")
    # Images and UploadedFile objects must remain in the current Streamlit session.
    snapshot = json.loads(json.dumps(thread, ensure_ascii=False, allow_nan=False))
    return _enqueue("save", thread["id"], thread=snapshot, open=open_chat)


def navigate_chat(chat_id: str | None) -> ChatStore:
    """Use None for a fresh landing page. Empty conversations have no history row."""
    return _enqueue("navigate", chat_id)


def active_chat() -> dict | None:
    """Read the selected conversation, including edits awaiting a receipt."""
    rows, route = _project(st.session_state)
    return rows[route]["thread"] if route in rows else None


def message_key(message: dict, index: int) -> str:
    """Archived turns keep their original position; newly completed replies carry a unique ID."""
    key = message.get("message_id")
    return key if isinstance(key, str) and key else f"saved-{index}"


def set_message_rating(request: object) -> None:
    """Apply a browser feedback click to the same completed reply it was rendered for."""
    if not isinstance(request, dict):
        return
    index, value = request.get("index"), request.get("value")
    if type(index) is not int or index < 0 or value not in ("up", "down", ""):
        return
    thread = active_chat()
    if not thread or request.get("chatId") != thread["id"] or index >= len(thread["messages"]):
        return
    messages = list(thread["messages"])
    message = messages[index]
    if (message.get("role") != "assistant" or message.get("kind") == "working"
            or request.get("key") != message_key(message, index) or message.get("rating", "") == value):
        return
    updated = dict(message)
    if value:
        updated["rating"] = value
    else:
        updated.pop("rating", None)
    messages[index] = updated
    # Ratings don't move the conversation to the front of the home screen.
    save_chat({**thread, "messages": messages})


def _valid_row(row):
    if not isinstance(row, dict) or not isinstance(row.get("version"), str):
        return False
    thread = row.get("thread")
    if not isinstance(thread, dict) or not all(
        isinstance(thread.get(field), str) for field in ("id", "title", "updated_at")
    ):
        return False
    versions, active = thread.get("versions"), thread.get("active_version")
    messages = thread.get("messages")
    if not (isinstance(versions, list) and isinstance(messages, list) and messages):
        return False
    if active is not None and (type(active) is not int or not 0 <= active < len(versions)):
        return False
    for i, version in enumerate(versions):
        if not isinstance(version, dict) or not isinstance(version.get("snapshot"), dict) or "parent" not in version:
            return False
        parent = version["parent"]
        if parent is not None and (type(parent) is not int or not 0 <= parent < i):
            return False
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            return False
        if not isinstance(message.get("text"), str):
            return False
        index = message.get("version")
        if message.get("kind") == "plan" and (type(index) is not int or not 0 <= index < len(versions)):
            return False
    return True


@lru_cache(maxsize=1)
def _public_examples() -> dict[str, dict]:
    recordings, _ = recording_history.load_recordings()
    rows = [{"version": recording_history.VERSION, "thread": thread} for thread in recordings.values()]
    for chat_id, title in RECORDING_TITLES.items():
        recordings[chat_id]["title"] = title
    if not all(_valid_row(row) and row["thread"].get("synthetic_example") is True for row in rows):
        raise ValueError("公开案例数据格式不正确。")
    return {row["thread"]["id"]: row for row in rows}


def _resolve_row(row: object) -> object:
    # Saved settings may outlive a replay update. Never restore conversation
    # text, attachment paths, or plan data from the browser.
    if not isinstance(row, dict) or not isinstance(row.get("thread"), dict):
        return None
    thread = row["thread"]
    chat_id = thread.get("id")
    if not isinstance(chat_id, str) or chat_id not in RECORDING_TITLES:
        return None
    clean = deepcopy(_public_examples()[chat_id])
    if isinstance(row.get("version"), str):
        clean["version"] = row["version"]
    target = clean["thread"]
    target["guided"] = thread.get("guided") is True
    mode = thread.get("preferences")
    if isinstance(mode, dict) and mode.get("response_mode") in ("快捷模式", "学习模式"):
        target["preferences"] = {"response_mode": mode["response_mode"]}
    for original, saved in zip(target["messages"], thread["messages"] if isinstance(thread.get("messages"), list) else []):
        if isinstance(saved, dict) and saved.get("message_id") == original["message_id"]:
            if saved.get("rating") in ("up", "down"):
                original["rating"] = saved["rating"]
    return clean


def _accept(state, snapshot):
    if not isinstance(snapshot, dict) or snapshot == state.get("_chat_store_last_snapshot"):
        return False
    state["_chat_store_last_snapshot"] = snapshot
    # An idle bridge can report the previous choice while the user's change is in flight.
    pending_tone = state.get("_pending_tone")
    if "tone" in snapshot and (not pending_tone or snapshot.get("toneReceipt") == pending_tone["id"]):
        from .reply_writing import DEFAULT_TONE, RESPONSE_TONES
        value = snapshot["tone"]
        tone = value if value in RESPONSE_TONES else DEFAULT_TONE
        if state.get("response_tone") != tone:
            state["response_tone"] = tone
        state.pop("_pending_tone", None)
    if snapshot.get("readable") and isinstance(snapshot.get("rows"), list):
        rows = [row for raw in snapshot["rows"] if _valid_row(row := _resolve_row(raw))]
        if len(rows) < len(snapshot["rows"]):
            state["_chat_store_error"] = "部分对话的记录格式无法读取，原数据已保留在此浏览器。"
        restored = {row["thread"]["id"]: row for row in rows}
        state["_chat_store_rows"] = {**deepcopy(_public_examples()), **restored}
        state["_chat_store_ready"] = True
        route = snapshot.get("route")
        state["_chat_store_route"] = route if isinstance(route, str) and route in RECORDING_TITLES else None
    else:
        state["_chat_store_rows"] = deepcopy(_public_examples())
        state["_chat_store_ready"] = True
        state["_chat_store_route"] = None
        state["_chat_store_error"] = "无法恢复浏览记录，已重新加载固定案例。"
    if snapshot.get("error"):
        state["_chat_store_error"] = snapshot["error"]

    queue = state.get("_chat_store_queue", [])
    if not queue:
        return False
    op, *rest = queue
    receipt_matches = snapshot.get("opId") == op["id"]
    # A peer/idle render can report the committed row before the writer's own
    # receipt is delivered. Only the exact operation ID proves this write.
    committed_save = (op["kind"] == "save" and state.get("_chat_store_rows", {}).get(
        op["chat_id"], {}).get("version") == op["id"])
    if not receipt_matches and not committed_save:
        return False
    if receipt_matches and snapshot.get("failed"):
        # Later edits made against a rejected revision cannot overwrite a newer tab's data.
        affected = op["targets"] if op["kind"] == "clear" else {op["chat_id"]}
        rest = [item for item in rest if item["chat_id"] not in affected]
    state["_chat_store_queue"] = rest
    return True


def remember_response_tone():
    state = st.session_state
    state["_pending_tone"] = {"id": uuid4().hex, "value": state["response_tone"]}


def sync_chat_store(*, pin_recordings: bool = False) -> ChatStore:
    """Mount once on every view and return the browser snapshot plus unacknowledged edits."""
    state = st.session_state
    queue = state.get("_chat_store_queue", [])
    examples = _public_examples()
    data = {"operation": queue[0] if queue else None, "toneEdit": state.get("_pending_tone")}
    if examples:
        data["examples"] = {
            "version": _EXAMPLE_VERSION,
            "ids": list(examples),
            "additions": [
                {"version": recording_history.VERSION, "ids": list(recording_history.LEGACY_ROUTES.values()),
                 "pinned": pin_recordings},
            ],
            "legacyRoutes": recording_history.LEGACY_ROUTES,
        }
    with st.container(key="chat_store_shell", height=1, border=False):
        result = _bridge(key="chat_browser_bridge", data=data, on_snapshot_change=lambda: None)
    # AppTest and other script-only clients don't mount the browser component.
    if result.snapshot is None and not st.context.headers.get("User-Agent"):
        rows, route = _project(state)
        state.update(_chat_store_rows=rows, _chat_store_route=route, _chat_store_ready=True, _chat_store_queue=[])
        return _view(state)
    if _accept(state, result.snapshot):
        # Send the next operation (or clear the consumed one) on the next component render.
        st.rerun()
    return _view(state)
