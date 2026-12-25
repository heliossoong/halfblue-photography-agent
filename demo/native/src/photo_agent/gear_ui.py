"""Personal equipment on this browser and a separate selection for this outing."""
from __future__ import annotations

import re
from dataclasses import asdict
from html import escape
from pathlib import Path
from uuid import uuid4

import streamlit as st
from streamlit.components import v2

from .gear import CATEGORIES, KINDS, GearItem, GearSpec, normalize_gear_model
from .gear_catalog import (
    CatalogMatch, available_brands, available_mounts, common_models, lookup_local, matched_lens_models,
)
from .gear_presentation import accessory_label, category_label, gear_display_name, gear_icon, inventory_card
from .gear_spec_ui import render_spec_editor, spec_draft_error

SETTINGS_PANEL_KEY = "settings_panel"
SETTINGS_TABS_KEY = "settings_tabs"
SETTINGS_TABS_MOUNT_KEY = "settings_tabs_mount"
TRIP_SETTINGS_TAB = "设备选项"

_UI = Path(__file__).resolve().parents[2] / "ui"
_SILHOUETTES = (_UI / "gear_silhouettes.svg").read_text(encoding="utf-8")
_store = v2.component("photography_gear_store", js=(_UI / "gear_store.js").read_text(encoding="utf-8"))
_category_menus = v2.component(
    "photography_gear_categories", isolate_styles=False,
    js=(_UI / "gear_categories.js").read_text(encoding="utf-8"),
    html="""
<div class="gear-compact-categories" role="group" aria-label="器材分类">
  <details class="gear-category-more" hidden>
    <summary aria-label="之前的设备分类">...</summary>
    <div class="gear-category-options"></div>
  </details>
  <span class="gear-current-category" aria-current="true" tabindex="-1"></span>
  <details class="gear-category-more" hidden>
    <summary aria-label="之后的设备分类">...</summary>
    <div class="gear-category-options"></div>
  </details>
</div>""",
)
_inventory_view = v2.component(
    "photography_gear_inventory", isolate_styles=False,
    js=(_UI / "gear_inventory.js").read_text(encoding="utf-8"),
    html=_SILHOUETTES + """
<div class="gear-collection-controls" role="group" aria-label="设备操作" hidden>
  <div class="gear-action-pair gear-edit-delete" role="group" aria-label="所选设备" hidden>
    <button type="button" class="gear-edit-button">编辑</button>
    <button type="button" class="gear-delete-button">删除</button>
  </div>
  <div class="gear-action-pair gear-delete-confirm" role="group" aria-label="确认删除" hidden>
    <button type="button" class="gear-delete-keep">保留</button>
    <button type="button" class="gear-delete-apply" aria-label="确认删除">确认</button>
  </div>
  <button type="button" class="gear-manage-button" aria-controls="gear-card-grid">管理</button>
  <button type="button" class="gear-add-button">添加</button>
</div>
<div id="gear-card-grid" class="gear-card-grid" role="group" hidden></div>
<p class="gear-empty-caption" hidden></p>""",
)
_editor_title = v2.component(
    "photography_gear_editor_title", isolate_styles=False,
    js=(_UI / "gear_editor_title.js").read_text(encoding="utf-8"),
    html=_SILHOUETTES + """
<div class="gear-editor-title">
  <span class="gear-art" aria-hidden="true">
    <svg viewBox="0 0 112 80" focusable="false"><use></use></svg>
  </span>
  <h2 tabindex="-1"></h2>
</div>""",
)
_model_picker = v2.component(
    "photography_gear_model", isolate_styles=False,
    js=(_UI / "gear_model.js").read_text(encoding="utf-8"),
    html="""
<div class="gear-model-picker">
  <label for="gear-model-search">设备型号</label>
  <div class="gear-model-control">
    <input id="gear-model-search" type="text" role="combobox" aria-autocomplete="list"
           aria-expanded="false" aria-controls="gear-model-results" autocomplete="off" spellcheck="false">
    <button class="gear-model-toggle" type="button" aria-label="展开型号列表" tabindex="-1"></button>
    <div class="gear-model-popup" hidden>
      <div class="gear-model-tabs" role="tablist" aria-label="设备型号分类" hidden></div>
      <div id="gear-model-page">
        <div id="gear-model-results" class="gear-model-results" role="listbox" aria-label="设备型号"></div>
      </div>
    </div>
  </div>
  <div class="gear-model-fallback" hidden>
    <p role="status">没有找到对应的型号，可以在下方填写。</p>
    <label for="gear-model-manual">手动填写型号</label>
    <input id="gear-model-manual" type="text" autocomplete="off">
  </div>
</div>
""",
)
_ND_STOPS = tuple(range(1, 16))
_MIST_STRENGTHS = ("1/8", "1/4", "1/2", "1", "2")
_SUPPORT_DIRECTIONS = ("水平旋转（左右）", "俯仰（上下）", "竖拍（翻转 90°）")
_LENS_TAB_ORDER = {"套头": 0, "定焦": 1, "变焦": 2}


def init_gear_storage():
    state = st.session_state
    with st.container(key="gear_store_shell", height=1, border=False):
        result = _store(key="gear_browser_bridge", data={"operation": state.get("gear_pending")},
                        on_snapshot_change=lambda: None)
    snapshot = result.snapshot
    if not isinstance(snapshot, dict):
        return
    if not snapshot.get("readable"):
        state["gear_storage_error"] = snapshot.get("error", "无法读取本地仓库。")
        state["gear_ready"] = False
        return
    try:
        items = {row["item"]["id"]: (GearItem.from_dict(row["item"]), row["version"])
                 for row in snapshot["rows"]}
    except (ValueError, TypeError, KeyError):
        state["gear_storage_error"] = "器材资料格式无法读取。已保留浏览器中的原记录。"
        state["gear_ready"] = False
        return
    state["gear_ready"] = True
    previous_items = _items()
    picked = [item_id for item_id in state.get("gear_trip_ids", previous_items) if item_id in items]
    picked.extend(item_id for item_id in items if item_id not in previous_items)
    state["gear_trip_ids"] = list(dict.fromkeys(picked))
    state["gear_items"] = items
    orders = snapshot.get("orders")
    orders = orders if isinstance(orders, dict) else {}
    order_ids, order_versions = {}, {}
    for category, order in orders.items():
        if category in CATEGORIES and isinstance(order, dict):
            ids, version = order.get("ids"), order.get("version")
            if isinstance(ids, list) and isinstance(version, str) and all(isinstance(i, str) for i in ids):
                order_ids[category] = ids
                order_versions[category] = version
    state["gear_order"] = order_ids
    state["gear_order_versions"] = order_versions
    pending = state.get("gear_pending", {})
    if snapshot.get("opId") and snapshot["opId"] == pending.get("id"):
        state.pop("gear_pending")
        if snapshot.get("error"):
            state["gear_storage_error"] = snapshot["error"]
        else:
            state.pop("gear_storage_error", None)
            state.pop("gear_editor", None)
            quick_add = state.get("gear_return_to_trip") and state.get("gear_trip_editor")
            if pending["kind"] == "save" and "gear_chat_ids" in state:
                item_id = pending["itemId"]
                if item_id in items and (item_id in state["gear_chat_ids"] or quick_add):
                    state["gear_chat_items"][item_id] = items[item_id][0]
                    if item_id not in state["gear_chat_ids"]:
                        state["gear_chat_ids"].append(item_id)
                    state["gear_chat_dirty"] = True
            if pending["kind"] == "save" and quick_add and state.get("ui_view") == "gear":
                _return_to_trip()


def _items():
    return st.session_state.get("gear_items", {})


def get_inventory_items() -> list[GearItem]:
    return [item for item, _ in _items().values()]


def get_trip_selection() -> list[GearItem]:
    state = st.session_state
    if "gear_chat_ids" in state:
        return [state["gear_chat_items"][key] for key in state["gear_chat_ids"]]
    items = _items()
    return [items[item_id][0] for item_id in st.session_state.get("gear_trip_ids", items) if item_id in items]


def mount_trip_selection(selection):
    """Historical carried equipment is available even in an empty browser inventory."""
    state = st.session_state
    # A checkbox with the same frontend identity can replay its old value after navigation.
    state["gear_trip_mount"] = state.get("gear_trip_mount", 0) + 1
    for key in list(state):
        if key.startswith("gear_trip_item_") or key in {"gear_chat_ids", "gear_chat_items", "gear_chat_dirty"}:
            state.pop(key)
    if selection is not None:
        items = [GearItem.from_dict(row) for row in selection]
        state["gear_chat_items"] = {item.id: item for item in items}
        state["gear_chat_ids"] = list(state["gear_chat_items"])


def _open_editor(original=None):
    item = original[0] if original else None
    st.session_state["gear_editor"] = {
        "form": uuid4().hex, "id": item.id if item else uuid4().hex, "base": original[1] if original else None,
        "original": item, "category": item.category if item else st.session_state["gear_category"],
    }
    st.session_state.pop("gear_storage_error", None)


def discard_gear_editor() -> None:
    state = st.session_state
    if state.pop("gear_editor", None) is not None and state.get("gear_ready"):
        state.pop("gear_storage_error", None)


def _queue(kind, item_id, base, item=None, **payload):
    state = st.session_state
    if kind == "reorder":
        base = state.get("gear_order_versions", {}).get(payload["category"])
    state["gear_pending"] = {
        **payload, "id": uuid4().hex, "kind": kind, "itemId": item_id, "base": base,
        "item": item.to_dict() if item else None,
    }
    st.rerun()


def _compatible_items(item_id, existing_ids, *, categories=("拍摄设备", "镜头"), key=None, panel_key=None):
    rows = _items()
    candidates = [i for i, (item, _) in rows.items() if item.category in categories and i != item_id]
    if not candidates:
        return existing_ids
    panel = st.container(key=panel_key) if panel_key else st
    return tuple(panel.multiselect(
        "适配器材（选填）", candidates, default=[i for i in existing_ids if i in candidates],
        format_func=lambda i: gear_display_name(rows[i][0]), help="选择已经试装或确认可以搭配的器材。", key=key,
    ))


def _lens_model_note(name, compatible):
    if name in compatible:
        return "适配我的相机（需裁切）" if compatible[name] else "适配我的相机"
    return ""


def _model_group(choice: CatalogMatch, category: str, brand: str) -> str:
    if category == "镜头":
        return choice.series
    if category == "拍摄设备":
        if brand or (choice.brand == "Apple" and choice.series.startswith("iPhone")):
            return choice.series
        return " · ".join(part for part in (choice.brand, choice.series) if part)
    return ""


def _spec_number(spec: GearSpec | None, *, height: bool = False) -> float | None:
    match = re.match(r"\s*[φΦØ]?\s*(\d+(?:\.\d+)?)\s*(cm|mm|m|厘米|毫米|米)?",
                     spec.value, re.I) if spec else None
    if not match:
        return None
    number, unit = float(match[1]), (match[2] or "").lower()
    if height:
        return number * {"m": 100, "米": 100, "mm": 0.1, "毫米": 0.1}.get(unit, 1)
    return number * {"m": 1000, "米": 1000, "cm": 10, "厘米": 10}.get(unit, 1)


def _inventory_label(item: GearItem) -> str:
    return re.sub(r"([\\`*_\[\]<>~:$&])", r"\\\1", gear_display_name(item))


def _editor_heading(heading, editing, kind=""):
    category = editing["category"]
    title = ("编辑" if editing["original"] else "添加") + category_label(category)
    with heading:
        _editor_title(key=f"gear_title_{editing['form']}", data={"title": title, "icon": gear_icon(category, kind)})


def _custom_name_input(panel, original: GearItem | None, key: str) -> str:
    return panel.text_input(
        "自定义设备名称（选填）", value=original.custom_name if original else "", key=key + "_custom_name",
    ).strip()


def _cancel_gear_editor():
    if st.session_state.get("gear_return_to_trip") and st.session_state.get("gear_trip_editor"):
        _return_to_trip()
    else:
        discard_gear_editor()


def _editor_actions(actions, key, *, disabled, adding):
    saving = bool(st.session_state.get("gear_pending"))
    cancel_slot = actions.container(width="content", gap=None) if adding else actions
    save = actions.button("保存", type="primary", disabled=disabled or saving, key=key + "_save")
    cancel_slot.button("取消", disabled=saving, key=key + "_cancel", on_click=_cancel_gear_editor)
    if saving:
        st.caption("正在保存更改…")
    return save


def _edit_nd_stops(panel, saved: GearSpec | None, key: str) -> tuple[str, bool]:
    text = saved.value if saved else ""
    match = re.fullmatch(r"\s*(\d+)(?:\s*[-–—~～至]\s*(\d+))?\s*档\s*", text)
    previous = (int(match[1]), int(match[2] or match[1])) if match else ()
    options = sorted(set(_ND_STOPS).union(previous))
    start, end = panel.columns(2)
    low = start.selectbox(
        "起始减光档", options, index=options.index(previous[0]) if previous else None,
        placeholder="选择档位", key=key + "_nd_low",
    )
    high = end.selectbox(
        "结束减光档", options, index=options.index(previous[1]) if previous else None,
        placeholder="选择档位", key=key + "_nd_high",
    )
    if low is None and high is None:
        if text and not previous:
            panel.caption(f"当前记录 · {text}")
        return text if not previous else "", False
    if low is None or high is None:
        panel.caption("请同时选择起始档和结束档。")
        return "", True
    if low > high:
        panel.error("起始减光档不能高于结束减光档。")
        return "", True
    if (low, high) == previous:
        return text, False
    return f"{low} 档" if low == high else f"{low}–{high} 档", False


def _edit_accessory(editing, key, actions):
    category, original = editing["category"], editing["original"]
    old = {spec.name: spec for spec in original.specs} if original else {}
    kinds = KINDS[category]
    panel = st.container(key="gear_editor_identity")
    kind = panel.selectbox(
        "滤镜类型" if category == "滤镜" else "支撑类型", kinds,
        index=kinds.index(original.kind) if original and original.kind in kinds else 0,
        key=key + "_kind",
    )
    custom_name = _custom_name_input(panel, original, key)
    values = {}
    if category == "滤镜":
        invalid = False
        if kind == "ND镜":
            saved = old.get("减光档数") if original and original.kind == kind else None
            values["减光档数"], invalid = _edit_nd_stops(panel, saved, key)
        elif kind == "柔光镜":
            field = "柔光强度"
            default = old[field].value if field in old and original.kind == kind else None
            choices = (*_MIST_STRENGTHS, default) if default and default not in _MIST_STRENGTHS else _MIST_STRENGTHS
            values[field] = panel.selectbox(
                field, choices, index=choices.index(default) if default else None, placeholder="选填", key=key + "_" + field,
            )
        elif kind == "其他滤镜":
            values["滤镜效果"] = panel.text_input(
                "滤镜效果（选填）", value=old["滤镜效果"].value if "滤镜效果" in old else "",
            )
        controlled = {"减光档数", "柔光强度", "滤镜口径", "滤镜效果"}
        with panel.expander("适配信息（选填）"):
            diameter = st.number_input("滤镜口径（mm）", min_value=1.0, step=1.0,
                                       value=_spec_number(old.get("滤镜口径")))
            if diameter is not None:
                values["滤镜口径"] = f"{diameter:g} mm"
            compatible = _compatible_items(editing["id"], original.compatible_ids if original else ())
    else:
        minimum, maximum = panel.columns(2)
        saved_low = _spec_number(old.get("最低高度"), height=True)
        saved_high = _spec_number(old.get("最高高度"), height=True)
        low = minimum.number_input("最低高度（cm）", min_value=0.0, step=1.0,
                                   value=saved_low)
        high = maximum.number_input("最高高度（cm）", min_value=0.0, step=1.0,
                                    value=saved_high)
        for field, number, saved in (("最低高度", low, saved_low), ("最高高度", high, saved_high)):
            if number is not None:
                # Keep source text and its qualifiers if the saved measurement was not edited.
                values[field] = old[field].value if saved == number else f"{number:g} cm"
        previous = [move.strip() for move in old["可调方向"].value.split("、") if move.strip()] if "可调方向" in old else []
        directions = tuple(dict.fromkeys((*_SUPPORT_DIRECTIONS, *previous)))
        moves = panel.multiselect("可调方向", directions, default=list(dict.fromkeys(previous)))
        values["可调方向"] = "、".join(moves)
        controlled = {"最低高度", "最高高度", "可调方向"}
        with panel.expander("适配信息（选填）"):
            compatible = _compatible_items(editing["id"], original.compatible_ids if original else ())
        invalid = low is not None and high is not None and low > high
        if invalid:
            panel.error("最低高度不能大于最高高度。")

    if _editor_actions(actions, key, disabled=invalid, adding=original is None):
        values = {name: value for name, value in values.items() if value}
        specs = [old[name] if name in old and old[name].value == value else GearSpec(name, value)
                 for name, value in values.items()]
        if original and kind == original.kind:
            specs.extend(spec for spec in original.specs if spec.name not in controlled)
        label = accessory_label(kind, values)
        if original and kind == original.kind and original.model != accessory_label(
            kind, {name: spec.value for name, spec in old.items()}
        ):
            label = original.model
        item = GearItem(editing["id"], category, kind, label, tuple(specs), compatible, custom_name=custom_name)
        _queue("save", item.id, editing["base"], item)


def _model_identity(category, original, key):
    catalog_kind = brand = mount = ""
    cameras = ()
    matching_only = False
    if category == "拍摄设备" and original is None:
        kind_col, brand_col = st.columns(2)
        catalog_kind = kind_col.selectbox("设备类别", KINDS[category], index=None, placeholder="",
                                         key=key + "_catalog_kind") or ""
        brands = available_brands(category, kind=catalog_kind)
        brand = brand_col.selectbox("品牌", brands, index=None, placeholder="",
                                    key=f"{key}_brand_{catalog_kind}") or ""
    elif category == "镜头" and original is None:
        brand_col, mount_col = st.columns(2)
        brands = available_brands("镜头")
        brand = brand_col.selectbox("品牌", brands, index=None, placeholder="", key=key + "_lens_brand") or ""
        mounts = available_mounts(brand)
        mount = mount_col.selectbox("卡口", mounts, index=None, placeholder="", key=f"{key}_mount_{brand}") or ""
        cameras = tuple(item for item, _ in _items().values()
                        if item.category == "拍摄设备" and item.kind == "相机" and item.facts.get("卡口"))
        if cameras:
            matching_only = st.checkbox("仅显示适配我的相机的镜头", key=key + "_matching_lenses")
    match = None
    fields = st.container(key="gear_model_identity_fields")
    if original:
        text = fields.text_input("型号", value=original.model, key=key + "_model").strip()
        model = normalize_gear_model(category, text)
        if model != original.model:
            matches = lookup_local(category, model, exact_only=True)
            if len(matches) == 1:
                model = matches[0].model
                if model != original.model:
                    match = matches[0]
    else:
        choices = common_models(category, kind=catalog_kind, brand=brand, mount=mount)
        compatible = matched_lens_models(choices, cameras) if cameras else {}
        if matching_only:
            choices = tuple(lens for lens in choices if lens.model in compatible)
        if category == "镜头":
            choices = tuple(sorted(choices, key=lambda lens: (
                _LENS_TAB_ORDER.get(lens.series, len(_LENS_TAB_ORDER)),
                lens.model not in compatible, compatible.get(lens.model, False),
            )))
        with fields:
            selection = _model_picker(
                key=f"{key}-match-{catalog_kind}-{brand}-{mount}-{matching_only}",
                data=[{"model": choice.model, "terms": choice.aliases,
                       "group": _model_group(choice, category, brand),
                       "note": _lens_model_note(choice.model, compatible)} for choice in choices],
                on_selection_change=lambda: None,
            ).selection or {}
        model = normalize_gear_model(category, str(selection.get("model", "")).strip())
        if selection.get("catalog"):
            match = next((choice for choice in choices if choice.model == model), None)
            model = match.model if match else ""
    same_model = original is not None and original.model == model
    variants = list(KINDS[category])
    kind = match.kind if match else original.kind if same_model else catalog_kind
    if model and not match and not catalog_kind:
        kind = fields.selectbox("器材类型", variants, index=variants.index(kind) if kind in variants else 0,
                                key=f"{key}_kind_{model}")
    return model, kind, match


def _edit(toolbar_actions):
    editing = st.session_state["gear_editor"]
    category, original = editing["category"], editing["original"]
    key = "gear_edit_" + editing["form"]
    with st.container(key="gear_editor_toolbar", horizontal=True, vertical_alignment="center"):
        heading = st.container(key="gear_editor_heading", width="content")
        actions = toolbar_actions
        if actions is None:
            actions = st.container(key="gear_editor_actions", horizontal=True, width="content")
    if category in ("滤镜", "支撑"):
        _editor_heading(heading, editing)
        _edit_accessory(editing, key, actions)
        return

    with st.container(key="gear_editor_identity"):
        model, kind, match = _model_identity(category, original, key)
        custom_name = _custom_name_input(st, original, key)
    _editor_heading(heading, editing, kind)
    same_model = original is not None and original.model == model
    specs = original.specs if same_model else ()
    if match:
        specs = tuple(GearSpec(name=s.key, value=s.value, confirmed=s.source_kind == "official",
                               source=s.source_title, url=s.source_url) for s in match.specs)
    with st.container(key="gear_editor_specs"):
        values = render_spec_editor(category, model, specs, editing, use_template=not (match or same_model))

    attached = ()
    if category != "拍摄设备" and model:
        attached = _compatible_items(
            editing["id"], original.compatible_ids if same_model else (),
            categories=("拍摄设备",) if category == "镜头" else ("拍摄设备", "镜头"),
            key=f"{key}_pair_{model}", panel_key="gear_editor_pairing",
        )
    if _editor_actions(actions, key, disabled=not model, adding=original is None):
        error = spec_draft_error(editing, model)
        if error:
            st.error(error)
            return
        item = GearItem(id=editing["id"], category=category, kind=kind, model=model, specs=values,
                        compatible_ids=attached, custom_name=custom_name)
        _queue("save", item.id, editing["base"], item)


def _render_inventory(category):
    state = st.session_state
    records = _items()
    pending = state.get("gear_pending")
    order = state.get("gear_order", {}).get(category, ())
    if pending and pending["kind"] == "reorder" and pending["category"] == category:
        order = pending["ids"]
    positions = {item_id: index for index, item_id in enumerate(order)}
    rows = sorted((row for row in records.values() if row[0].category == category),
                  key=lambda row: (positions.get(row[0].id, len(positions)), gear_display_name(row[0]).casefold()))
    items = []
    for item, version in rows:
        sources = {s.url: s.source for s in item.specs if s.url}
        items.append({
            **asdict(inventory_card(item)), "id": item.id, "version": version,
            "details": [(s.name, s.value, not s.confirmed) for s in item.specs],
            "sources": list(sources.items()),
        })
    label = category_label(category)
    if not items:
        state.pop("gear_manage_category", None)
    managing = state.get("gear_manage_category") == category
    action = _inventory_view(key=f"gear_inventory_cards_{category}", on_action_change=lambda: None,
                             data={"items": items, "category": label, "managing": managing,
                                   "pending": bool(pending)}).action
    if state.get("ui_view") != "gear" or pending or not action or action.get("category") != label:
        return
    kind = action.get("kind")
    if kind == "manage" and not managing and items:
        state["gear_manage_category"] = category
        st.rerun()
    if kind == "done" and managing:
        state.pop("gear_manage_category")
        st.rerun()
    if kind == "add" and not managing:
        _open_editor()
        st.rerun()
    if not managing:
        return

    versions = {item.id: version for item, version in rows}
    if kind == "reorder":
        ids = action.get("ids")
        if (isinstance(ids, list) and all(isinstance(i, str) for i in ids)
                and len(ids) == len(versions) and set(ids) == versions.keys()):
            _queue("reorder", None, None, category=category, ids=ids)
        st.warning("器材列表刚刚更新，请重试调整顺序。")
    elif kind == "edit":
        item_id = action.get("id")
        if isinstance(item_id, str) and item_id in versions and versions[item_id] == action.get("version"):
            _open_editor(records[item_id])
            st.rerun()
        st.warning("器材资料刚刚更新，请重新选择后修改。")
    elif kind == "delete_many":
        targets = action.get("targets")
        if isinstance(targets, list) and targets and all(
            isinstance(target, dict) and isinstance(target.get("id"), str)
            and target["id"] in versions and target.get("version") == versions[target["id"]] for target in targets
        ):
            _queue("delete_many", None, None, targets=targets)
        st.warning("所选器材刚刚更新，请重新选择后删除。")


def _gear_category_changed() -> None:
    state = st.session_state
    if not state.get("gear_pending"):
        discard_gear_editor()
        state.pop("gear_trip_editor", None)


def _compact_category_changed() -> None:
    state = st.session_state
    index = state.get("gear_compact_categories", {}).get("select")
    if (state.get("ui_view") == "gear" and state.get("gear_ready") and not state.get("gear_pending")
            and type(index) is int and 0 <= index < len(CATEGORIES) and CATEGORIES[index] != state.get("gear_category")):
        state["gear_category"] = CATEGORIES[index]
        _gear_category_changed()


def render_gear_page():
    state = st.session_state
    editing = state.get("gear_editor")
    pending = state.get("gear_pending")
    ready = state.get("gear_ready")
    toolbar_actions = None
    with st.container(key="gear_surface"):
        state.setdefault("gear_category", state.get("gear_active_category", CATEGORIES[0]))
        with st.container(key="gear_page_toolbar", gap=None):
            if state.get("ui_view") == "gear":
                back_help = "返回设备选项" if state.get("gear_return_to_trip") else None
                st.button("返回", help=back_help, type="tertiary",
                          on_click=_return_to_trip, key="gear_return_plan", disabled=bool(pending))
            with st.container(key="gear_categories", gap=None):
                category = st.radio("器材分类", CATEGORIES, label_visibility="collapsed",
                                    horizontal=True, format_func=category_label, key="gear_category",
                                    disabled=bool(pending or not ready), on_change=_gear_category_changed)
                if state.get("ui_view") == "gear":
                    _category_menus(key="gear_compact_categories", on_select_change=_compact_category_changed,
                                    data={"labels": [category_label(item) for item in CATEGORIES],
                                          "selected": CATEGORIES.index(category), "disabled": bool(pending or not ready)})
            if ready and editing and editing["original"] is None:
                toolbar_actions = st.container(key="gear_editor_actions", horizontal=True, width="content")
        state["gear_active_category"] = category
        if state.get("gear_manage_category", category) != category:
            state.pop("gear_manage_category", None)
        with st.container(key="gear_inventory_panel"):
            with st.container(key="gear_inventory_body"):
                error = state.get("gear_storage_error")
                if error:
                    st.warning(error)
                if not ready:
                    if not error:
                        st.caption("正在读取本地器材…")
                elif editing:
                    with st.container(key="gear_editor_surface"):
                        _edit(toolbar_actions)
                elif pending and pending["kind"] not in ("reorder", "delete_many"):
                    st.caption("正在保存更改…")
                else:
                    _render_inventory(category)


def _trip_to_warehouse(category):
    state = st.session_state
    if state.get("gear_editor", {}).get("category") != category:
        state.pop("gear_editor", None)
    state["gear_category"] = category
    state["gear_active_category"] = category
    state.pop("gear_manage_category", None)
    if not state.get("gear_editor"):
        _open_editor()
    state.setdefault("gear_return_to_trip", state["ui_view"])
    state["gear_trip_editor"] = True
    state[SETTINGS_PANEL_KEY] = False
    state["ui_view"] = "gear"


def _return_to_trip():
    state = st.session_state
    discard_gear_editor()
    previous_view = state.pop("gear_return_to_trip", None)
    state.pop("gear_trip_editor", None)
    state["ui_view"] = previous_view if previous_view in ("plan", "field", "gear") else "plan"
    if previous_view:
        state[SETTINGS_TABS_KEY] = TRIP_SETTINGS_TAB
        # A fresh browser tab group applies the requested default after returning.
        state[SETTINGS_TABS_MOUNT_KEY] = state.get(SETTINGS_TABS_MOUNT_KEY, 0) + 1
    state[SETTINGS_PANEL_KEY] = bool(previous_view)


def _trip_check(item_id, key):
    state = st.session_state
    # Navigation can unmount this checkbox earlier in the same rerun.
    if key not in state:
        return
    picked = [item.id for item in get_trip_selection() if item.id != item_id]
    if state[key]:
        picked.append(item_id)
    if "gear_chat_ids" in state:
        if item_id in _items():
            state["gear_chat_items"][item_id] = _items()[item_id][0]
        state["gear_chat_ids"] = picked
        state["gear_chat_dirty"] = True
    else:
        state["gear_trip_ids"] = picked


def render_trip_attachments(devices: list[GearItem]) -> None:
    picked = sorted(
        devices,
        key=lambda item: (CATEGORIES.index(item.category), gear_display_name(item).casefold()),
    )
    for item in picked:
        st.html(f'<span class="planning-attachment">{escape(gear_display_name(item))}</span>', width="content")


def render_trip_picker() -> None:
    state = st.session_state
    items_by_id = {key: row[0] for key, row in _items().items()}
    items_by_id.update(state.get("gear_chat_items", {}))
    with st.container(key="trip_panel"):
        if not state.get("gear_ready"):
            st.caption(state.get("gear_storage_error") or "正在读取本地器材…")
            return
        picked_ids = {item.id for item in get_trip_selection()}
        for category in CATEGORIES:
            label = category_label(category)
            with st.container(key=f"trip_module_{category}", gap=None):
                with st.container(key=f"trip_heading_{category}", horizontal=True, gap=None,
                                  horizontal_alignment="distribute", vertical_alignment="center"):
                    st.subheader(label, anchor=False, width="content")
                    st.button(f"添加{label}", key=f"gear_trip_add_{category}", icon=":material/add:", type="tertiary",
                              on_click=_trip_to_warehouse, args=(category,))
                if items := [item for item in items_by_id.values() if item.category == category]:
                    for item in sorted(items, key=lambda gear: gear_display_name(gear).casefold()):
                        key = f"gear_trip_item_{state.get('gear_trip_mount', 0)}_{item.id}"
                        st.checkbox(_inventory_label(item), value=item.id in picked_ids,
                                    key=key, on_change=_trip_check, args=(item.id, key))
                else:
                    st.caption("暂无设备")
