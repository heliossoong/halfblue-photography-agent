"""Keep per-case preferences separate from immutable replay messages."""
import streamlit as st

from .chat_store import active_chat, save_chat
from .gear_ui import mount_trip_selection
from .models import RESPONSE_TONES, shenzhen_today
from .shooting_strategy import BEGINNER, LEGACY_LEVEL
from datetime import timedelta


def planning_date_bounds():
    today = shenzhen_today()
    return today, today + timedelta(days=7)


def set_guided(thread, enabled):
    save_chat({**thread, "guided": bool(enabled)})


def activate(thread):
    """Restore the selected case and its equipment."""
    state = st.session_state
    thread_id = thread["id"] if thread else None
    if (thread_id, (thread or {}).get("updated_at")) == state.get("mounted_chat"):
        return
    widget_scope = (thread_id, (thread or {}).get("active_version"))
    if state.get("settings_scope") != widget_scope:
        if thread:
            prefs = _saved_preferences(thread)
            state["radius_km"] = int(prefs["radius_km"])
            state["experience_mode"] = prefs["experience_mode"]
            state["response_mode"] = prefs["response_mode"]
            mount_trip_selection(prefs["selection"])
        else:
            mount_trip_selection(None)
        state["settings_scope"] = widget_scope
    state["mounted_chat"] = (thread_id, (thread or {}).get("updated_at"))

def _saved_preferences(thread):
    index = thread["active_version"]
    data = thread["input"] if index is None else thread["versions"][index]["snapshot"]["planning_input"]
    gear = data.get("gear_plan") or {}
    experience = data.get("experience_mode") or next(
        (mode for mode, level in LEGACY_LEVEL.items() if level == data.get("photography_level")), BEGINNER)
    return {
        "radius_km": data["radius_km"], "experience_mode": experience,
        "response_mode": data["response_mode"], "response_tone": data.get("response_tone", RESPONSE_TONES[0]),
        "selection": gear.get("carried", thread.get("selection", [])),
        **thread.get("preferences", {}),
    }


def remember_chat_response_mode(chat_id, key):
    thread = active_chat()
    if not thread or thread["id"] != chat_id or key not in st.session_state:
        return
    mode = st.session_state[key]
    st.session_state["response_mode"] = mode
    if mode != _saved_preferences(thread)["response_mode"]:
        prefs = {**thread.get("preferences", {}), "response_mode": mode}
        save_chat({**thread, "preferences": prefs})
