"""Resolve replay media from the bundled examples only."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_DIR = ROOT / "data" / "recording_histories"
CAMPUS_ID = "4ba4f8bdb7775c7598fa0ca6b5d4213b"
PARK_ID = "c3ea1b8a252e5ea5982d7e7d62dd0f80"
LEGACY_ROUTES = {"case-a": CAMPUS_ID, "case-b": PARK_ID}
VERSION = "recording-histories-20261130"
PLAN_SOURCE = "课堂录制 · 合成计划"
FORECAST_SOURCE = "NOAA GEFS · 2026-11-28 深圳拍摄时段归档预报"
FORECAST_LINKS = (
    ("17 时云量 · Open-Meteo", "https://open-meteo.com/en/docs/previous-runs-api"),
    ("14–20 时降水概率 · NOAA GEFS",
     "https://noaa-gefs-pds.s3.amazonaws.com/gefs.20261127/18/atmos/pgrb2sp25/gec00.t18z.pgrb2s.0p25.f018.idx"),
)
PARK_LIGHT_REPLY_ID = "9cf57bbba1c9563b96e5502160ed82df"


@dataclass(frozen=True)
class RecordedPhoto:
    path: Path
    alt: str
    caption: str
    thumbnail: Path | None = None
    preview_panels: tuple[Path, ...] = ()


def media_path(src):
    path = Path(src)
    root = PUBLIC_DIR / "images"
    if (path.parent != Path("images") or path.suffix not in {".jpg", ".svg"}
            or (PUBLIC_DIR / path).resolve().parent != root):
        raise ValueError("配图路径无效。")
    return root / path.name


@lru_cache(maxsize=1)
def load_recordings():
    threads = json.loads((PUBLIC_DIR / "threads.json").read_text(encoding="utf-8"))
    if len(threads) != 2 or {t["id"] for t in threads} != {CAMPUS_ID, PARK_ID}:
        raise ValueError("演示案例不完整。")
    media = {}
    for thread in threads:
        for message in thread["messages"]:
            key = thread["id"], message["message_id"]
            if key in media:
                raise ValueError("重复的消息标识。")
            media[key] = tuple(RecordedPhoto(
                media_path(item["src"]), item["alt"], item["caption"],
                media_path(item["thumbnail"]) if item.get("thumbnail") else None,
                tuple(media_path(src) for src in item.get("preview_panels", ())),
            ) for item in message.get("photos", ()))
    return {t["id"]: t for t in threads}, media


def recorded_photos(chat_id, message):
    return load_recordings()[1].get((chat_id, message.get("message_id")), ())
