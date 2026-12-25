"""Read user attachments in memory for a single conversation turn."""

from __future__ import annotations

from io import BytesIO
from pathlib import PurePath
from PIL import Image, UnidentifiedImageError
from .models import ValidationError

MAX_ATTACHMENTS = 4
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 24 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
}


def _verify_image(data, mime):
    try:
        with Image.open(BytesIO(data)) as img:
            if Image.MIME.get(img.format) != mime:
                raise ValidationError("图片内容与文件格式不一致。")
            if img.width * img.height > MAX_IMAGE_PIXELS:
                raise ValidationError("请先将图片缩至 5000 万像素以内。")
            img.verify()
        # Some formats defer decoding until pixels are requested.
        with Image.open(BytesIO(data)) as img:
            img.load()
    except (OSError, Image.DecompressionBombError, UnidentifiedImageError, SyntaxError) as exc:
        raise ValidationError("图片无法读取，请重新导出为 JPG、PNG 或 WebP。") from exc


def make_attachment(name, data, mime, role):
    """Construct an attachment for live session state; filenames and bytes stay in memory."""
    name = PurePath(str(name).replace("\\", "/")).name
    expected = _TYPES.get(PurePath(name).suffix.lower())
    if not expected:
        raise ValidationError("支持 JPG、PNG 和 WebP。")
    supplied = (mime or "").split(";", 1)[0].strip().lower()
    if supplied not in {"", expected, "application/octet-stream", "image/jpg" if expected == "image/jpeg" else expected}:
        raise ValidationError("附件类型与扩展名不一致，请检查文件。")
    if not data or len(data) > MAX_FILE_BYTES:
        raise ValidationError("请选择不超过 10 MiB 的有效图片。")
    _verify_image(data, expected)
    return {"name": name, "data": data, "mime": expected, "role": role, "kind": "image"}


def validate_attachments(attachments):
    if len(attachments) > MAX_ATTACHMENTS:
        raise ValidationError("每次最多添加 4 个附件。")
    if sum(len(item["data"]) for item in attachments) > MAX_TOTAL_BYTES:
        raise ValidationError("每次附件合计最多 24 MiB，请分批发送。")
