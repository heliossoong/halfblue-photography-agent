"""Local Streamlit replay of the two scripted photography sessions."""
from __future__ import annotations

import sys
from datetime import timedelta
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlsplit

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from photo_agent import APP_NAME  # noqa: E402
from photo_agent.attachment_ui import (  # noqa: E402
    camera_menu, clear_draft, draft, render_draft, render_recorded_photos, render_upload,
)
from photo_agent.chat_actions import render_message_tools  # noqa: E402
from photo_agent.chat_layout import NAVIGATION_KEY, commit_view, inject_chat_layout  # noqa: E402
from photo_agent.chat_store import (  # noqa: E402
    RECORDING_TITLES, navigate_chat, remember_response_tone,
    sync_chat_store,
)
from photo_agent.conversation import (  # noqa: E402
    activate, planning_date_bounds, remember_chat_response_mode, set_guided,
)
from photo_agent.date_picker import date_form_field, read_selection, render_dates  # noqa: E402
from photo_agent.gear_ui import (  # noqa: E402
    discard_gear_editor, get_trip_selection, init_gear_storage, render_gear_page,
    render_trip_attachments, render_trip_picker, SETTINGS_PANEL_KEY, SETTINGS_TABS_KEY,
    SETTINGS_TABS_MOUNT_KEY, TRIP_SETTINGS_TAB,
)
from photo_agent.home_weather_ui import render_home_weather, render_home_weather_cards  # noqa: E402
from photo_agent.interface import (  # noqa: E402
    brand, enhance_planning_composer, inject_styles, plan_items, planning_intro, spaced_middle_dot,
)
from photo_agent.models import PlaceCandidate, PlanCard, PlanningInput, ShootContext, ValidationError  # noqa: E402
from photo_agent.origin_ui import render_origin_editor  # noqa: E402
from photo_agent.reply_layout import metrics_markdown, reply_layout  # noqa: E402
from photo_agent.reply_writing import RESPONSE_TONES, reply_emphasis  # noqa: E402
from photo_agent.recording_history import CAMPUS_ID, FORECAST_LINKS, FORECAST_SOURCE, PARK_ID  # noqa: E402
from photo_agent.planning_chat import load_input, restore_plan  # noqa: E402
from photo_agent.shooting_strategy import (  # noqa: E402
    DIFFICULTY_HELP, MODES, display_shooting_mode,
)
from photo_agent.solar import format_azimuth  # noqa: E402
st.set_page_config(page_title=APP_NAME, page_icon="📷", layout="wide")

REPLAY_NOTICE = "这是 HalfBlue 演示版，请查看「最近对话」中的演示案例。"


def start_new_conversation() -> None:
    navigate("plan")
    navigate_chat(None)
    activate(None)
    state = st.session_state
    clear_draft(f"home_{state.get('planning_conversation', 0)}")
    state["goal_text"] = ""
    state.pop("chat_running", None)
    state.pop("portfolio_notice", None)
    state["planning_conversation"] = state.get("planning_conversation", 0) + 1


def open_conversation(chat_id: str) -> None:
    st.session_state.pop("portfolio_notice", None)
    navigate("plan")
    navigate_chat(chat_id)


def leave_conversation() -> None:
    st.session_state[SETTINGS_PANEL_KEY] = False
    start_new_conversation()


def open_planning() -> None:
    state = st.session_state
    if state["ui_view"] == "gear" and state.get("gear_pending"):
        return
    chat_id, _ = state.get("mounted_chat", (None, None))
    if chat_id:
        leave_conversation()
    else:
        state[SETTINGS_PANEL_KEY] = False
        navigate("plan")


def open_gear_inventory() -> None:
    state = st.session_state
    state[SETTINGS_PANEL_KEY] = False
    navigate("gear")


def apply_navigation_request() -> None:
    state = st.session_state
    request = state.get(NAVIGATION_KEY, {}).get("navigation")
    if not isinstance(request, dict):
        return
    view = request.get("view")
    request_id = request.get("id")
    if view not in ("plan", "field", "gear") or type(request_id) is not int:
        return
    if request_id <= state.get("client_navigation_id", 0):
        return
    state["client_navigation_id"] = request_id
    if view == "plan":
        open_planning()
    else:
        navigate(view)



def render_chat_history(store) -> None:
    with st.container(key="chat_history", gap="small"):
        with st.container(key="chat_history_header", horizontal=True, gap=None, wrap=False, vertical_alignment="bottom"):
            st.html('<h2 id="recent-chats" tabindex="-1">最近对话</h2>')
        with st.container(key="chat_history_list", gap=None):
            for chat_id, label in RECORDING_TITLES.items():
                with st.container(key=f"chat_history_row_{chat_id}", horizontal=True, gap=None, wrap=False):
                    st.button(label, key=f"chat_open_{chat_id}", type="tertiary",
                              on_click=open_conversation, args=(chat_id,), width="stretch")


def navigate(view: str) -> None:
    state = st.session_state
    if state.get("ui_view") == "gear" and view != "gear":
        if not state.get("gear_pending"):
            discard_gear_editor()
        state.pop("gear_return_to_trip", None)
        state.pop("gear_trip_editor", None)
    if view == "field":
        state["open_trial_requested"] = True
        view = "plan"
    state["ui_view"] = view


def render_reply_prose(text, *, opening=False, field_rows=True, multiple_emphasis=False):
    clipboard, markup = reply_layout(text, opening=opening, field_rows=field_rows, multiple_emphasis=multiple_emphasis)
    if markup:
        st.html(f'<div class="chat-reply-paragraphs">{markup}</div>')
    return clipboard


def render_plan_details(
    candidate: PlaceCandidate, plan: PlanCard, context: ShootContext, planning: PlanningInput, *, scope: str,
    title: str | None = None, device_label: str | None = None,
) -> str:
    device = device_label or planning.device_model or planning.device_type
    gear = planning.gear_plan
    if gear is not None:
        mode = display_shooting_mode(gear)
        if mode == "M":
            mode = "M 档"
    else:
        mode = {"手机自动模式": "自动", "手机专业模式": "专业"}.get(planning.device_type, "")
    if candidate.candidate_id.startswith("mock:") and device == "样例手机 A":
        device = "手机 A"
    metrics = (
        ("拍摄时段", f"{context.recommended_start:%H:%M}–{context.recommended_end:%H:%M}"),
        ("日落时间", context.sunset_time.strftime("%H:%M")),
        ("日落方位", format_azimuth(context.sunset_azimuth_deg)),
        ("总云量", "暂无" if context.cloud_cover_total_pct is None else f"{context.cloud_cover_total_pct}%"),
        ("降水概率", "暂无" if context.precipitation_probability_pct is None else f"{context.precipitation_probability_pct}%"),
        ("设备与档位", spaced_middle_dot(" · ".join(part for part in (device, mode) if part))),
    )
    steps = tuple(reply_emphasis(spaced_middle_dot(step))[0] for step in plan.operation_steps)
    title = spaced_middle_dot(title.strip() if isinstance(title, str) and title.strip() else candidate.display_name)
    goal = reply_emphasis(spaced_middle_dot(plan.goal_interpretation))[0]
    fallback = reply_emphasis(spaced_middle_dot(plan.fallback_plan))[0]
    st.subheader(title, anchor=False)
    st.html(f'<p class="chat-plan-goal">{escape(goal)}</p>')
    with st.container(key=f"plan_metrics_{scope}"):
        for label, value in metrics:
            st.metric(label, value)
    plan_items("到场后怎么做", steps)
    st.markdown(
        f'<p class="plan-fallback"><strong>备选方案：</strong>{escape(fallback)}</p>',
        unsafe_allow_html=True,
    )
    lines = [title, goal, metrics_markdown(metrics), "到场后怎么做",
             "\n".join("- " + step.replace("\n", "\n  ") for step in steps), "备选方案：" + fallback]
    if context.source == FORECAST_SOURCE:
        lines.append(render_citations(FORECAST_LINKS))
    return "\n\n".join(lines)


def render_plan_answer(thread, message, index):
    version = message["version"]
    record = thread["versions"][version]
    saved = restore_plan(record["snapshot"])
    plan, context, candidates = (saved[key] for key in ("plan", "context", "candidates"))
    candidate = next(place for place in candidates if place.candidate_id == plan.recommended_candidate_id)
    opening = render_reply_prose(spaced_middle_dot(message["text"]), opening=True)
    with st.container(key=f"plan_detail_{version}"):
        st.caption("固定计划 · 2026 年 11 月 28 日归档预报")
        details = render_plan_details(
            candidate, plan, context, saved["planning_input"], scope=str(version),
            title=message.get("plan_title"),
            device_label={CAMPUS_ID: "手机", PARK_ID: "微单相机"}.get(thread["id"]) if version == 0 else None,
        )
        render_recorded_photos(thread["id"], message, index)
    return "\n\n".join((opening, details))


def citation_kind(url, known_kind=None):
    if known_kind in ("image", "document", "web", "video", "audio"):
        return known_kind
    # A query string can mention an uploaded photo even when the linked page is HTML.
    suffix = Path(unquote(urlsplit(url).path)).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".heic", ".heif", ".svg", ".tif", ".tiff", ".bmp"}:
        return "image"
    if suffix in {".pdf", ".txt", ".md", ".doc", ".docx", ".odt", ".ppt", ".pptx", ".xls", ".xlsx", ".csv", ".rtf"}:
        return "document"
    if suffix in {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".ogv", ".mpeg", ".mpg"}:
        return "video"
    if suffix in {".mp3", ".m4a", ".aac", ".wav", ".flac", ".oga", ".ogg", ".opus", ".aif", ".aiff"}:
        return "audio"
    return "web"


def render_citations(links):
    # Callers supply URLs from the local source catalogs. Free text and OCR stay literal.
    types = {"web": "网页", "document": "文档", "image": "图片", "video": "视频", "audio": "音频"}
    anchors, text = [], []
    for label, url, *metadata in links:
        kind = citation_kind(url, metadata[0] if metadata else None)
        name = escape(label)
        divider = '<span class="chat-citation-divider" aria-hidden="true">·</span>' if anchors else ""
        anchors.append(
            f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" aria-label="{types[kind]}：{name}">'
            f'<span class="chat-citation-icon" data-kind="{kind}" aria-hidden="true"></span>'
            f'<span class="chat-citation-label">{name}</span>{divider}</a>'
        )
        text.append(f"{label} {url}")
    if anchors:
        st.html(f'<p class="chat-citations">{" ".join(anchors)}</p>')
    return " · ".join(text)



def resolve_reply(message):
    text = spaced_middle_dot(message["text"])
    return render_reply_prose(text, multiple_emphasis=True)


def render_response_mode(*, in_chat=False):
    modes = ("快捷模式", "学习模式")
    key, index, callback_args = "response_mode", 0, ()
    if in_chat:
        chat_id, version = st.session_state["settings_scope"]
        key = f"chat_response_mode_{chat_id}_{version}"
        # The settings popover can remount its frontend after the first render.
        index = modes.index(st.session_state.get(key, st.session_state["response_mode"]))
        callback_args = (chat_id, key)
    selected = st.radio(
        "回答模式", modes, index=index, key=key, horizontal=True,
        label_visibility="visible" if in_chat else "collapsed",
        format_func={"快捷模式": "快速", "学习模式": "学习"}.get,
        on_change=remember_chat_response_mode if in_chat else None,
        args=callback_args,
        disabled=in_chat and bool(st.session_state.get("chat_running")),
    )
    if in_chat:
        st.session_state["response_mode"] = selected
    return selected


def render_conversation(thread, *, running, planning_active):
    state = st.session_state
    with st.container(key="chat_thread", gap=None):
        if thread["id"] == PARK_ID:
            st.caption("固定课堂回放 · 公园配图为构图或光位示意，建议为脚本内容。")
        else:
            st.caption("固定课堂回放 · 建议为脚本内容，照片为拍摄记录或参考。")
        user_index = -1
        for index, message in enumerate(thread["messages"]):
            if message["role"] == "user":
                user_index += 1
                with st.container(key=f"chat_user_{user_index}", gap=None):
                    with st.container(key=f"chat_bubble_{user_index}", gap=None):
                        render_recorded_photos(thread["id"], message, index)
                        if message["text"]:
                            st.text(message["text"])
                    render_message_tools(thread["id"], index, message, message["text"])
            else:
                with st.container(key=f"chat_answer_{index}"):
                    if message.get("kind") == "plan":
                        reply_text = render_plan_answer(thread, message, index)
                    else:
                        reply_text = resolve_reply(message)
                        render_recorded_photos(thread["id"], message, index)
                    if reply_text:
                        render_message_tools(thread["id"], index, message, reply_text)
        with st.container(key="chat_dock", gap=None):
            scope = thread["id"]
            composer = st.container(key="chat_composer_surface")
            with composer:
                render_input(scope, home=False, use_model=state.get("use_dify", False), disabled=running, thread=thread)
                render_draft(scope)
                render_composer_status(scope, thread=thread, disabled=running)
                if state.get("portfolio_notice") == scope:
                    render_reply_prose(REPLAY_NOTICE)
            st.html('<p class="chat-footer-note">固定案例回放 · 不会生成新回答。</p>')


def capture_submission(scope, text_key, trip_fields):
    # A storage acknowledgement can rerun the script before the form is rendered.
    # Capture the native submission in its widget callback, ahead of that rerun.
    state = st.session_state
    location_key, date_key, initial_dates, previous_trip = trip_fields
    change = previous_trip and (
        state.get(location_key, "").strip() != previous_trip[0]
        or tuple(read_selection(date_key, initial_dates)) != tuple(initial_dates)
    )
    if change or state.get(text_key, "").strip() or draft(scope)["items"]:
        state["portfolio_notice"] = scope
        state[text_key] = ""
        clear_draft(scope)


def close_guided_mode(toggle_key, thread):
    st.session_state[toggle_key] = False
    if thread:
        set_guided(thread, False)


def render_composer_status(scope, *, devices=(), thread=None, disabled=False):
    state = st.session_state
    toggle_key = f"sop_plan_{scope}"
    guided = state.get(toggle_key, False)
    if not guided and not devices:
        return
    with st.container(key="composer_status", horizontal=True, gap="xxsmall", vertical_alignment="center"):
        if guided:
            st.button(
                "关闭引导模式", key=f"close_guided_{scope}", type="tertiary", icon=":material/lightbulb:",
                disabled=disabled, on_click=close_guided_mode, args=(toggle_key, thread),
            )
        if devices:
            render_trip_attachments(devices)


def render_trip_fields(scope, thread, *, open_panel, disabled):
    state = st.session_state
    today, last_day = planning_date_bounds()
    saved_place = None
    previous_trip = None
    if thread:
        version = thread["active_version"]
        trip = thread["input"] if version is None else thread["versions"][version]["snapshot"]["planning_input"]
        model = load_input(trip)
        origin = model.location_text
        initial = model.candidate_dates or (model.target_date,)
        location_key = f"chat_location_{thread['id']}_{version}"
        date_key = f"chat_date_{thread['id']}_{version}"
        saved_place = model.origin_place
        previous_trip = (origin.strip(), saved_place)
    else:
        state.setdefault("location_text", "深圳大学")
        location_key, origin = "location_text", ""
        initial = (today + timedelta(days=1),)
        date_key = f"shoot_dates_{scope}_current"
    location = render_origin_editor(location_key, origin, saved_place, open_panel=open_panel,
                                    disabled=disabled)
    dates = render_dates(date_key, initial, today=today, last_day=last_day,
                         extra_dates=initial, disabled=disabled)
    return location, dates, (location_key, date_key, initial, previous_trip)


def render_input(scope, *, home, use_model, disabled=False, thread=None):
    row = "planning_row" if home else "chat_reply_row"
    add = "planning_add" if home else "chat_add"
    with st.container(key=row, horizontal=True, wrap=False, vertical_alignment="bottom", gap=None):
        panel = st.popover("参考内容", icon=":material/add:", key=add, type="tertiary",
                           on_change="rerun", disabled=disabled)
        with panel, st.container(key=f"{add}_content", gap="small"):
            toggle_key = f"sop_plan_{scope}"

            def save_guided_preference():
                if thread:
                    set_guided(thread, st.session_state[toggle_key])

            st.toggle(
                "引导模式", key=toggle_key, value=bool(thread and thread.get("guided")),
                on_change=save_guided_preference, disabled=disabled, width="stretch",
                help="先一起确定拍摄需求，确认安排后再生成计划。",
            )
            location, target, trip_fields = render_trip_fields(scope, thread, open_panel=panel.open, disabled=disabled)
            render_upload(scope, add)
        with st.form("planning_form" if home else "chat_reply_form", border=False,
                     clear_on_submit=False, enter_to_submit=False):
            _, date_key, initial_dates, _ = trip_fields
            date_form_field(date_key, initial_dates)
            with st.container(key="composer_text_and_send", horizontal=True, wrap=False,
                              vertical_alignment="bottom", gap=None):
                text = st.text_area(
                    "拍摄目标" if home else "继续对话", key="goal_text" if home else "revision_text",
                    height=68, label_visibility="collapsed", disabled=disabled,
                    placeholder="描述你想拍的画面" if home else "继续对话",
                    max_chars=None if home else 2000,
                )
                send = st.form_submit_button(
                    "发送", type="primary", key="generate_plan" if home else "update_plan",
                    icon=":material/arrow_upward:", disabled=disabled,
                    on_click=capture_submission, args=(scope, "goal_text" if home else "revision_text", trip_fields),
                )
        if st.session_state.pop("open_trial_requested", False):
            st.session_state[f"trial_menu_{scope}"] = True
        camera_menu(scope, use_model=use_model, disabled=disabled)
        st.html(f'<span hidden data-composer-scope="{escape(scope, quote=True)}" data-composer-draft="{draft(scope)["token"]}"></span>')
    return text, send, location, target


state = st.session_state
use_dify = False
state.setdefault("ui_view", "plan")
if state["ui_view"] == "field" or st.query_params.get("view") == "field":
    navigate("field")
    if st.query_params.get("view") == "field":
        del st.query_params["view"]
# These settings remain available when the landing form gives way to a conversation.
# Keep the landing radio responsive. The chat radio uses its own key per saved version.
for preference in ("location_text", "radius_km", "experience_mode", "response_tone"):
    if preference in state:
        state[preference] = state[preference]
state.setdefault("response_mode", "快捷模式")
inject_styles(PROJECT_ROOT)
init_gear_storage()
store = sync_chat_store(pin_recordings=True)
if st.context.headers.get("User-Agent") and ("gear_ready" not in state or not store.ready):
    st.stop()
thread = store.threads.get(store.route)
try:
    activate(thread)
except (KeyError, IndexError, TypeError, ValidationError):
    st.error("无法打开这段历史对话。请返回首页或选择其他对话。")
    thread = None
    activate(None)
planning_active = state["ui_view"] == "plan"
inject_chat_layout(apply_navigation_request)

with st.container(key="top_nav"):
    weather_col, brand_col, utilities_col = st.columns(3, vertical_alignment="center")
    header_weather = weather_col.container(key="header_weather", width="content")
    with brand_col, st.container(key="brand_home", width="content", gap=None):
        brand()
    with utilities_col, st.container(key="header_utilities", horizontal=True, vertical_alignment="center"):
        st.button("返回主界面", icon=":material/home:", key="nav_plan", type="tertiary", on_click=open_planning,
                  disabled=not planning_active and bool(state.get("gear_pending")))
        st.button("查看我的设备", icon=":material/backpack:", key="view_my_devices", type="tertiary",
                  on_click=open_gear_inventory, disabled=not planning_active)
        header_settings = st.container(key="header_settings", width="content")
    with header_settings:
        settings_panel = st.popover(
            "拍摄设置", icon=":material/settings:", key=SETTINGS_PANEL_KEY, on_change="rerun",
            disabled=bool(state.get("gear_trip_editor")),
        )
        selected_tab = state.get(SETTINGS_TABS_KEY)
        selected_tab = {"本次携带": TRIP_SETTINGS_TAB, "运行与测试": "运行测试"}.get(selected_tab, selected_tab)
        tab_labels = ["高级参数", TRIP_SETTINGS_TAB]
        with settings_panel, st.container(key=SETTINGS_TABS_KEY, gap=None):
            # Mount all panes so a tab click can show the browser's existing controls.
            mount = state.get(SETTINGS_TABS_MOUNT_KEY, 0)
            tabs = st.tabs(
                tab_labels, key=f"settings_tab_group_{mount}",
                default=selected_tab if selected_tab in tab_labels else None, on_change="ignore",
            )
            with tabs[0]:
                state.setdefault("radius_km", 10)
                radius_km = st.slider("出行半径（公里）", 1, 30, key="radius_km")
                experience_mode = st.radio(
                    "操作难度", MODES, key="experience_mode", horizontal=True, help=DIFFICULTY_HELP,
                )
                response_tone = st.radio(
                    "预设风格", RESPONSE_TONES, key="response_tone", horizontal=True,
                    on_change=remember_response_tone,
                )
                if thread:
                    render_response_mode(in_chat=True)
            with tabs[-1]:
                render_trip_picker()
    home_weather = render_home_weather(header_weather)

with st.container(key="gear_view"):
    render_gear_page()

conversation = state.get("planning_conversation", 0)
running = False
planning_page = st.container(key="planning_page", gap=None)
with planning_page:
    if store.error:
        with st.container(key="chat_storage_notice"):
            st.warning(store.error)
    if thread:
        render_conversation(thread, running=running, planning_active=planning_active)

if thread is None:
    landing = planning_page.container(key="planning_landing", gap=None)
    planning_first_screen = landing.container(key="planning_first_screen")
    with planning_first_screen.container(key="planning_view"):
        with st.container(key="planning_composer"):
            planning_intro(st.session_state.get("response_mode", "快捷模式"), conversation)
            st.caption("离线演示 · 固定案例回放 · 首页天气为模拟数据")
            with st.container(key="planning_surface"):
                scope = f"home_{conversation}"
                render_input(scope, home=True, use_model=use_dify)
                render_draft(scope)
                render_composer_status(scope, devices=get_trip_selection())
            response_mode = render_response_mode()
        if state.get("portfolio_notice") == scope:
            render_reply_prose(REPLAY_NOTICE)
    with landing.container(key="planning_weather"):
        render_home_weather_cards(home_weather)
    with planning_page:
        render_chat_history(store)

enhance_planning_composer()

turn_count = sum(message["role"] == "user" for message in thread["messages"]) if thread else 0
page = "thread" if thread else "home"
chat_id = thread["id"] if thread else ""
commit_view(state["ui_view"], page, chat_id, turn_count,
            home_visit=0 if store.pending else conversation,
            history_expanded=False,
            navigation_id=state.get("client_navigation_id", 0),
            )
