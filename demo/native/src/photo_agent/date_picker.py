"""State shared by the landing composer and the active plan's date editor."""
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from uuid import uuid4

import streamlit as st
import streamlit.components.v2 as v2

_UI = Path(__file__).resolve().parents[2] / "ui"
_picker = v2.component(
    "halfblue_shoot_dates",
    html="""<span class="hb-date-label">拍摄日期（可多选）</span><details class="hb-shoot-dates"><summary></summary><div class="hb-calendar">
      <div class="hb-calendar-heading"><button type="button" data-step="-1" aria-label="上个月">‹</button>
      <strong aria-live="polite"></strong><button type="button" data-step="1" aria-label="下个月">›</button></div>
      <div class="hb-calendar-week" aria-hidden="true"></div>
      <div class="hb-calendar-days" role="group" aria-label="选择拍摄日期，可多选"></div>
    </div></details>""",
    js=(_UI / "date_picker.js").read_text(encoding="utf-8"),
    css=(_UI / "date_picker.css").read_text(encoding="utf-8"),
    isolate_styles=False,
)


_transport = v2.component(
    "halfblue_shoot_date_draft", js=(_UI / "date_draft.js").read_text(encoding="utf-8"),
)


def _draft_id(key):
    if "_shoot_date_session" not in st.session_state:
        st.session_state["_shoot_date_session"] = uuid4().hex
    return st.session_state["_shoot_date_session"] + ":" + key


def read_selection(key, initial):
    stored = st.session_state.get(key)
    # An already-open session can still have the previous native one-date widget.
    if type(stored) is date:
        return (stored,)
    value = stored.get("days") if isinstance(stored, Mapping) else None
    if value is None:
        return initial
    try:
        if not isinstance(value, list) or len(value) > 8:
            return ()
        return tuple(sorted({date.fromisoformat(item) for item in value}))
    except (TypeError, ValueError):
        return ()


def render_dates(key, initial, *, today, last_day, extra_dates=(), disabled=False):
    selected = read_selection(key, initial)
    selected_iso = [day.isoformat() for day in selected]
    _picker(
        key=key + "_editor",
        data={"id": _draft_id(key), "days": selected_iso, "today": today.isoformat(), "last": last_day.isoformat(),
              "extra": [day.isoformat() for day in extra_dates], "disabled": disabled},
    )
    return selected


def date_form_field(key, initial):
    # Mount inside the native form. Streamlit submits this field and the typed
    # message in the same widget-state batch even when the popover is open.
    days = [day.isoformat() for day in read_selection(key, initial)]
    with st.container(key="shoot_date_transport", gap=None):
        _transport(key=key, data={"id": _draft_id(key), "days": days},
                   default={"days": days}, on_days_change=lambda: None)
