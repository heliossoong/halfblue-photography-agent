"""Session-only composer drafts and attachment previews."""
from __future__ import annotations

from base64 import b64encode
from functools import lru_cache
from html import escape
from io import BytesIO
from itertools import groupby
from mimetypes import guess_type
from pathlib import PurePath
from uuid import uuid4


import streamlit as st
from PIL import Image, ImageOps

from .attachments import MAX_FILE_BYTES, make_attachment, validate_attachments

from .recording_history import PARK_ID, PARK_LIGHT_REPLY_ID, recorded_photos


IMAGES = ["jpg", "jpeg", "png", "webp"]

THUMBNAIL_EDGE = 432

# Recording message IDs persist when the user reopens or edits a conversation.
_CAMPUS_LOCATIONS_REPLY_ID = "edb87dfe10015d1b8cfdafc10c379aa8"
_CAMPUS_TRIAL_PAIR_ID = "80ec0b41eb955fb8b721f811116d31f2"
_PARK_STYLE_REPLY_ID = "a470fde3f7b55be8abdb6dbe480b940d"


def draft(scope):
    drafts = st.session_state.setdefault("composer_drafts", {})
    current = drafts.setdefault(scope, {})
    current.setdefault("items", [])
    current.setdefault("generation", 0)
    current.setdefault("error", "")
    if "token" not in current:
        current["token"] = uuid4().hex
    return current


def clear_draft(scope):
    st.session_state.get("composer_drafts", {}).pop(scope, None)


def _receive(scope, widget, role, panel, token):
    value = st.session_state.get(widget)
    current = st.session_state.get("composer_drafts", {}).get(scope)
    if not value or not current or current["token"] != token:
        return
    try:
        uploads = value if isinstance(value, list) else [value]
        # A multi-file widget can replay its entire value on a rerun. Compare
        # the actual bytes so a second photo with the same name still arrives.
        items = list(current["items"])
        for file in uploads:
            data = file.getvalue()
            if any(item["role"] == role and item["name"] == file.name and item["data"] == data for item in items):
                continue
            item = make_attachment(file.name, data, file.type, role)
            if role == "trial":
                items = [prior for prior in items if prior["role"] != "trial"]
            items.append(item)
        validate_attachments(items)
        current.update(items=items, error="")
        st.session_state[panel] = False
    except (ValueError, OSError) as exc:
        current["error"] = str(exc)
    current["generation"] += 1


def render_upload(scope, panel, *, trial=False, camera=False):
    role = "trial" if trial else "attachment"
    source = "camera" if camera else role
    current = draft(scope)
    key = f"upload_{source}_{scope}_{current['token']}_{current['generation']}"
    args = (scope, key, role, panel, current["token"])
    if camera:
        st.camera_input("拍摄试拍照片", key=key, on_change=_receive, args=args)
    else:
        st.file_uploader(
            "从相册选择试拍" if trial else "参考内容",
            type=IMAGES, accept_multiple_files=not trial,
            max_upload_size=MAX_FILE_BYTES // (1024 * 1024), key=key, on_change=_receive, args=args,
            help=None if trial else "JPG、PNG、WebP",
        )


def camera_menu(scope, *, use_model, disabled=False):
    panel_key = f"trial_menu_{scope}"
    popover = st.popover(
        "添加试拍", icon=":material/photo_camera:", key=panel_key, type="tertiary",
        on_change="rerun", disabled=disabled,
    )
    with popover, st.container(key=f"trial_options_{scope}", gap="small"):
        if not use_model:
            st.caption("仅在本机预览图片，演示版不会分析新照片。")
        source = st.radio("照片来源", ["相册选图", "拍一张"], horizontal=True,
                          label_visibility="collapsed", key=f"trial_source_{scope}")
        if source == "相册选图":
            render_upload(scope, panel_key, trial=True)
        elif popover.open:
            render_upload(scope, panel_key, trial=True, camera=True)
            st.caption("相机无法打开时，可从相册选图。")


def _remove(scope, index):
    current = draft(scope)
    if index < len(current["items"]):
        current["items"].pop(index)
    current["error"] = ""


def _image_thumbnail(data):
    with Image.open(BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((THUMBNAIL_EDGE, THUMBNAIL_EDGE))
        image = image.convert("RGBA")
        result = Image.new("RGB", image.size, "white")
        result.paste(image, mask=image.getchannel("A"))
        out = BytesIO()
        result.save(out, format="JPEG", quality=85)
    return "image/jpeg", out.getvalue()


def _thumbnail(item):
    if "thumbnail" not in item:
        item["thumbnail"] = _image_thumbnail(item["data"])
    return item["thumbnail"]


@st.dialog("查看附件", width="large", on_dismiss="rerun")
def _view_attachment(label, kind, key, original):
    with st.container(key="attachment_viewer", gap="small"):
        st.text(label)
        if original is None:
            st.caption("原件仅在上传时的会话可用。请重新上传后查看。")
        elif kind == "image":
            st.image(original["data"], width="stretch")


def _render_attachment_card(item, key, *, original=None, remove=None):
    name = str(item.get("name") or item.get("label") or "附件")
    label = ("试拍 · " if item.get("role") == "trial" else "") + name
    label_html = escape(label)
    suffix = PurePath(name).suffix[1:].lower()
    extension = {"jpeg": "jpg"}.get(suffix, suffix)
    file_type = extension.upper() if suffix in IMAGES else "附件"
    kind = "image"
    preview = _thumbnail(original) if original is not None else None
    if preview:
        mime, bitmap = preview
        data_url = b64encode(bitmap).decode("ascii")
        media = f'<img src="data:{mime};base64,{data_url}" alt="">'
    else:
        media = f'<span class="halfblue-attachment-fallback">{file_type}</span>'
    with st.container(key=f"attachment_tile_{key}", width=128, gap=None):
        st.html(
            f'<div class="halfblue-attachment-card" data-attachment-kind="{kind}" aria-hidden="true">'
            f'<div class="halfblue-attachment-media">{media}</div>'
            f'<div class="halfblue-attachment-label" title="{label_html}">'
            f'<span class="halfblue-attachment-type">{file_type}</span>'
            f'<span class="halfblue-attachment-name">{label_html}</span></div></div>'
        )
        # Preserve literal filenames in Streamlit's Markdown widget labels.
        literal_label = "".join(f"\\{char}" if char in r"\`*_{}[]()#+.!|<>:~-"
                                else char for char in label)
        if st.button(f"查看 {literal_label}", key=f"attachment_preview_{key}", type="tertiary", width="stretch"):
            _view_attachment(label, kind, key, original)
        if remove is not None:
            scope, index = remove
            st.button(f"移除 {name}", key=f"remove_attachment_{index}", help=f"移除 {name}",
                      type="tertiary", icon=":material/close:", on_click=_remove, args=(scope, index))


def render_draft(scope):
    current = draft(scope)
    if current["error"]:
        st.error(current["error"])
    if not current["items"]:
        return
    with st.container(key="composer_previews", horizontal=True, wrap=False, gap="small"):
        for index, item in enumerate(current["items"]):
            _render_attachment_card(item, f"draft_{scope}_{index}", original=item, remove=(scope, index))


@lru_cache(maxsize=32)
def _recorded_photo_source(path):
    # Fixed history assets travel with their message so a session media URL
    # cannot expire between navigation and the browser fetching the image.
    mime = guess_type(path.name)[0]
    encoded = b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


@st.dialog("查看配图", width="large", on_dismiss="rerun")
def _view_recorded_original(photo):
    with st.container(key="recording_original"):
        try:
            original = _recorded_photo_source(photo.path)
        except OSError:
            st.warning("暂时无法打开配图。恢复演示文件后可重试。")
        else:
            st.image(original, alt=photo.alt, width=2560)
        st.caption(photo.caption)


def render_recorded_photos(chat_id, message, index):
    originals = recorded_photos(chat_id, message)
    photos = [p for p in originals if p.path.is_file()]
    if len(photos) != len(originals):
        st.caption("配图缺失，请恢复完整演示文件后刷新。仍可阅读这段对话。")
    # A lighting diagram and the following photographs occupy separate rows in the same reply.
    groups = groupby(photos, key=lambda p: p.path.name.startswith("park-light-"))
    message_id = message.get("message_id")
    location_choices = message_id == _CAMPUS_LOCATIONS_REPLY_ID
    trial_pair = message_id == _CAMPUS_TRIAL_PAIR_ID
    for row, (is_diagram, group) in enumerate(groups):
        items = list(group)
        panels = items[0].preview_panels if is_diagram and len(items) == 1 else ()
        if len(panels) == 3 and all(panel.is_file() for panel in panels):
            # The three panels share a full-size overview in the image viewer.
            cards = [(items[0], panel, label, f"光位示意 · {label}")
                     for panel, label in zip(panels, ("面光", "侧逆光", "剪影"))]
        else:
            cards = [(photo, photo.thumbnail if photo.thumbnail and photo.thumbnail.is_file() else photo.path,
                      photo.alt, photo.caption) for photo in items]
        style_examples = message_id == _PARK_STYLE_REPLY_ID and len(items) == 3
        lighting_examples = message_id == PARK_LIGHT_REPLY_ID and len(cards) == 3
        if is_diagram or message.get("kind") == "plan" or style_examples or lighting_examples:
            card_width, card_prefix = "stretch", "recording_photo"
        elif location_choices:
            card_width, card_prefix = 250, "recording_photo_location"
        else:
            card_width = 235 if len(items) == 3 else 250
            card_prefix = "recording_photo"
        row_key = f"archived_photos_{index}_{row}"
        if location_choices:
            row_key += "_campus_locations"
        elif trial_pair:
            row_key += "_campus_trial_pair"
        elif style_examples:
            row_key += "_park_styles"
        elif lighting_examples:
            row_key += "_park_lighting"
        with st.container(key=row_key, horizontal=True, wrap=not (location_choices or lighting_examples), gap="small"):
            for column, (photo, preview, label, caption) in enumerate(cards):
                key = f"{index}_{row}_{column}"
                card_key = f"{card_prefix}_{key}"
                if chat_id == PARK_ID and photo.path.suffix == ".jpg":
                    card_key += "_park_photo"
                with st.container(key=card_key, width=card_width, gap=None):
                    try:
                        image = _recorded_photo_source(preview)
                    except OSError:
                        st.caption("配图暂时无法读取，可继续阅读对话。")
                    else:
                        st.image(image, alt=label, width=2560)
                        media_label = "示意图" if photo.path.suffix == ".svg" else "原图"
                        if st.button(f"查看{media_label}：{label}", key=f"open_recording_original_{key}", type="tertiary"):
                            _view_recorded_original(photo)
                    st.caption(caption)
