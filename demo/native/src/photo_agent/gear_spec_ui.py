"""Inline specification fields and per-model drafts for the local inventory editor."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import streamlit as st
from streamlit.components import v2

from .gear import GearSpec


_UI = Path(__file__).resolve().parents[2] / "ui"
_focus_name = v2.component(
    "photography_gear_spec_focus", js=(_UI / "gear_spec_focus.js").read_text(encoding="utf-8"),
)


_BASIC_FIELDS = {
    "拍摄设备": ("拍摄模式", "操作能力", "拍摄 App", "内置镜头", "卡口"),
    "镜头": ("焦段", "最大光圈", "卡口", "滤镜口径"),
    "灯光": ("功能", "接口"),
}


@dataclass
class _DraftRow:
    name: str = ""
    value: str = ""
    confirmed: bool = True
    original: GearSpec | None = None
    id: str = field(default_factory=lambda: uuid4().hex)

    def as_spec(self) -> GearSpec | None:
        name, value = self.name.strip(), self.value.strip()
        if not name or not value:
            return None
        if self.original and (name, value) == (self.original.name.strip(), self.original.value.strip()):
            return GearSpec(name, value, self.confirmed, self.original.source, self.original.url)
        return GearSpec(name, value, self.confirmed)


def _rows_for_model(editing, category, model, specs, use_template):
    drafts = editing.setdefault("spec_drafts", {})
    if model not in drafts:
        rows = [_DraftRow(spec.name, spec.value, spec.confirmed, original=spec) for spec in specs]
        if use_template:
            known = {spec.name for spec in specs}
            rows.extend(_DraftRow(name) for name in _BASIC_FIELDS[category] if name not in known)
        drafts[model] = rows
    return drafts[model]


def spec_draft_error(editing: dict, model: str) -> str:
    """Validate populated rows on save, allowing optional parameters to be left blank."""
    names = set()
    for row in editing.get("spec_drafts", {}).get(model, ()):
        if not row.value.strip():
            continue
        name = row.name.strip()
        if not name:
            return "有一项参数已填写数值，请补上参数名。"
        if name in names:
            return "存在重名参数，请合并后保存。"
        names.add(name)
    return ""


def _remember(row: _DraftRow, attribute: str, widget_key: str):
    setattr(row, attribute, st.session_state[widget_key])


def _append_row(rows: list[_DraftRow], editing: dict):
    if not rows or rows[-1].name.strip() or rows[-1].value.strip():
        rows.append(_DraftRow())
    editing["focus_spec"] = {"row": rows[-1].id, "request": uuid4().hex}


def _source_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme in ("http", "https") and bool(parts.netloc)
    except ValueError:
        return False


def _render_row(row: _DraftRow, rows: list[_DraftRow]):
    name_key = "gear_spec_name_" + row.id
    value_key = "gear_spec_value_" + row.id
    confirm_key = "gear_spec_confirm_" + row.id
    with st.container(key="gear_spec_row_" + row.id):
        st.text_area("参数名", value=row.name, placeholder="参数名", height="content", key=name_key,
                     label_visibility="collapsed", on_change=_remember, args=(row, "name", name_key))
        st.text_area("参数值", value=row.value, placeholder="参数值", height="content", key=value_key,
                     label_visibility="collapsed", on_change=_remember, args=(row, "value", value_key))
        spec = row.as_spec()
        with st.container(key="gear_spec_tools_" + row.id, horizontal=True, gap=None):
            st.checkbox("已确认", value=row.confirmed, key=confirm_key,
                        on_change=_remember, args=(row, "confirmed", confirm_key))
            if spec and spec.url and _source_url(spec.url):
                st.link_button("查看来源", spec.url, type="tertiary", key="gear_spec_source_" + row.id)
            st.button("移除", key="gear_spec_remove_" + row.id, type="tertiary",
                      on_click=rows.remove, args=(row,))
    return spec


def render_spec_editor(category: str, model: str, specs: tuple[GearSpec, ...],
                       editing: dict, *, use_template: bool) -> tuple[GearSpec, ...]:
    focus = editing.pop("focus_spec", None)
    rows = _rows_for_model(editing, category, model, specs, use_template) if model else []
    with st.container(key="gear_spec_list"):
        with st.container(key="gear_spec_heading", horizontal=True):
            st.subheader("功能与参数", anchor=False, width="content")
            if model:
                st.button("添加参数", icon=":material/add:", key="gear_spec_add", type="tertiary",
                          disabled=bool(st.session_state.get("gear_pending")), on_click=_append_row, args=(rows, editing))
        if not model:
            with st.container(key="gear_spec_preview"):
                labels = "".join(f"<li>{escape(name)}</li>" for name in _BASIC_FIELDS[category])
                st.html(f'<ul class="gear-spec-preview-list" aria-label="基础参数">{labels}</ul>')
            return ()
        result = []
        with st.container(key="gear_spec_table", gap=None):
            for row in rows:
                spec = _render_row(row, rows)
                if spec:
                    result.append(spec)
        if focus and any(row.id == focus["row"] for row in rows):
            _focus_name(data=focus, key="gear_spec_focus")
    return tuple(result)
