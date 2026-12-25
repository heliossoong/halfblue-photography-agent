"""Display the saved inventory without changing its records or confirmation state."""

from __future__ import annotations

from dataclasses import dataclass

from .gear import GearItem


@dataclass(frozen=True)
class InventoryCard:
    title: str
    kind: str
    icon: str


def accessory_label(kind: str, values: dict[str, str]) -> str:
    """The existing storage name for filters and supports with no separate model."""
    if kind in ("ND镜", "CPL镜", "柔光镜", "其他滤镜"):
        tag = values.get("减光档数") or values.get("柔光强度") or values.get("滤镜效果")
        parts = (kind, tag, values.get("滤镜口径"))
    else:
        low, high = values.get("最低高度"), values.get("最高高度")
        height = ""
        if low and high:
            height = f"{low.removesuffix(' cm')}–{high}" if low != high else f"固定高度 {low}"
        elif low:
            height = f"最低 {low}"
        elif high:
            height = f"最高 {high}"
        parts = (kind, height, values.get("可调方向"))
    return " · ".join(part for part in parts if part)


_ICONS = {
    "手机": "phone", "运动相机": "action_camera", "拍摄设备": "camera",
    "镜头": "lens", "滤镜": "filter", "支撑": "support", "灯光": "light",
}


def gear_icon(category: str, kind: str = "") -> str:
    return _ICONS.get(kind) or _ICONS[category]


def category_label(category: str) -> str:
    return "相机" if category == "拍摄设备" else category


def _default_gear_name(item: GearItem) -> str:
    if item.category in ("滤镜", "支撑"):
        values = {spec.name: spec.value for spec in item.specs}
        if item.model == accessory_label(item.kind, values):
            return item.kind
    return item.model or item.kind


def gear_display_name(item: GearItem) -> str:
    return item.custom_name or _default_gear_name(item)


def inventory_card(item: GearItem) -> InventoryCard:
    fallback = _default_gear_name(item)
    title = item.custom_name or fallback
    subtitle = fallback if item.custom_name else item.kind
    if title == subtitle or title.startswith(subtitle + " · "):
        subtitle = ""
    return InventoryCard(title, subtitle, gear_icon(item.category, item.kind))
