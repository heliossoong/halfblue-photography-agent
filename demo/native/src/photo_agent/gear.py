"""Personal inventory, verified compatibility and immutable per-outing equipment choices."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any

from .models import ValidationError

# Inventory records and saved plans use these stable keys. Labels are formatted by the UI.
CATEGORIES = ("拍摄设备", "镜头", "灯光", "支撑", "滤镜")
KINDS = {
    "拍摄设备": ("手机", "相机", "运动相机"),
    "镜头": ("可换镜头", "手机外接镜头"),
    "滤镜": ("ND镜", "CPL镜", "柔光镜", "其他滤镜"),
    "支撑": ("三脚架", "独脚架", "稳定器", "其他支撑"),
    "灯光": ("闪光灯", "常亮灯", "其他灯光"),
}


def normalize_gear_model(category: str, model: str) -> str:
    if category == "拍摄设备":
        return re.sub(r"^\s*Apple\s+(?=iPhone\b)", "", model, flags=re.IGNORECASE)
    return model


@dataclass(frozen=True)
class GearSpec:
    name: str
    value: str
    confirmed: bool = True
    source: str = "手动填写"
    url: str = ""


@dataclass(frozen=True)
class GearItem:
    id: str
    category: str
    kind: str
    model: str
    specs: tuple[GearSpec, ...] = ()
    compatible_ids: tuple[str, ...] = ()
    custom_name: str = ""

    @property
    def facts(self) -> dict[str, str]:
        return {s.name: s.value for s in self.specs if s.confirmed and s.value.strip()}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "kind": self.kind,
            "model": self.model,
            "specs": [asdict(s) for s in self.specs],
            "compatible_ids": list(self.compatible_ids),
            "custom_name": self.custom_name,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GearItem:
        if not isinstance(data, dict) or not all(
            isinstance(data.get(k), str) and data[k].strip() for k in ("id", "category", "kind", "model")
        ):
            raise ValidationError("器材记录缺少型号或类别。")
        if data["category"] not in CATEGORIES:
            raise ValidationError("器材记录的类别无效。")
        specs = []
        for spec in data.get("specs", ()):
            if (
                not isinstance(spec, dict)
                or not isinstance(spec.get("name"), str)
                or not isinstance(spec.get("value"), str)
            ):
                raise ValidationError("器材规格格式无效。")
            specs.append(
                GearSpec(
                    spec["name"],
                    spec["value"],
                    spec.get("confirmed") is True,
                    str(spec.get("source", "")),
                    str(spec.get("url", "")),
                )
            )
        links = data.get("compatible_ids", ())
        if not isinstance(links, (list, tuple)) or not all(isinstance(i, str) for i in links):
            raise ValidationError("适配关系格式无效。")
        custom_name = data.get("custom_name", "")
        if not isinstance(custom_name, str):
            raise ValidationError("自定义设备名称格式无效。")
        category = data["category"]
        model = normalize_gear_model(category, data["model"])
        return cls(data["id"], category, data["kind"], model, tuple(specs), tuple(links), custom_name.strip())


def _facts(item: GearItem) -> dict:
    return {
        "id": item.id,
        "category": item.category,
        "kind": item.kind,
        "model": item.model,
        "specs": item.facts,
        "compatible_ids": list(item.compatible_ids),
    }


def _modes(body: GearItem) -> tuple[str, ...]:
    facts = body.facts
    raw = facts.get("拍摄模式", "")
    aliases = {
        "自动": r"全自动|智能自动|(?<!程序)自动(?:[档挡]|模式|$|[、，, /])|\bAUTO\b",
        "P": r"程序自动|程序曝光|(?<![a-z])P(?![a-z])",
        "A": r"光圈优先|(?<![a-z])A(?:v)?(?![a-z])",
        "S": r"快门优先|(?<![a-z])(?:S|Tv)(?![a-z])",
        "M": r"手动曝光|手动模式|(?<![a-z])M(?![a-z])",
        "专业": r"专业模式|\bPro\b",
    }
    known = tuple(name for name, pattern in aliases.items() if re.search(pattern, raw, re.I))
    if body.kind != "手机":
        return known
    # A preset must be explicitly named in a confirmed mode or feature list.
    entries = re.split(r"[、，,；;／/\n]", f"{raw}、{facts.get('拍摄功能', '')}")
    presets = {
        "夜景": r"夜景|超级夜景|夜间|night",
        "人像": r"人像|大师人像|徕卡人像|portrait",
        "长曝光": r"长曝光|流光快门|long exposure",
    }
    return known + tuple(
        mode for mode, pattern in presets.items()
        if any(re.fullmatch(rf"(?:支持)?(?:{pattern})(?:模式|拍照|拍摄)?", entry.strip(" 。"), re.I)
               for entry in entries)
    )


def _mount_key(name: str) -> str:
    value = (
        unicodedata.normalize("NFKC", name).casefold()
        .replace("索尼", "sony")
        .replace("尼康", "nikon")
        .replace("佳能", "canon")
        .replace("富士", "fujifilm")
    )
    key = re.sub(r"[\s_－-]|卡口|mount", "", value)
    if key in {"e", "fe", "sonyfe"}:
        return "sonye"
    if key in {"rf", "rfs", "canonrfs"}:
        return "canonrf"
    if key in {"z", "zdx", "nikonzdx"}:
        return "nikonz"
    if key in {"x", "fujix"}:
        return "fujifilmx"
    return key


def _mount(item: GearItem) -> str:
    return _mount_key(item.facts.get("卡口", ""))


def native_lens_matches(body: GearItem, lens_mount: str) -> bool:
    """Match the confirmed physical mount without assuming an adapter."""
    body_mount = _mount(body)
    return body.kind == "相机" and bool(body_mount) and body_mount == _mount_key(lens_mount)


@dataclass(frozen=True)
class GearPlan:
    carried: tuple[GearItem, ...]
    requested_primary_id: str | None
    primary_id: str | None
    selected_ids: tuple[str, ...]
    suggested_device: str | None
    suggestions: tuple[str, ...]
    reason: str
    shooting_mode: str
    experience_mode: str
    generated_by: str

    @property
    def primary(self) -> GearItem | None:
        return next((i for i in self.carried if i.id == self.primary_id), None)

    @property
    def selection_title(self) -> str:
        return (
            "建议使用" if self.primary else ("AI 推荐设备" if self.generated_by == "AI" else "规则推荐设备")
        )

    @property
    def recommended_names(self) -> tuple[str, ...]:
        names = {i.id: i.model for i in self.carried}
        return tuple(names[i] for i in self.selected_ids) + self.suggestions

    @property
    def device_type(self) -> str:
        kind = self.primary.kind if self.primary else self.suggested_device
        if kind == "手机":
            return "手机专业模式" if self.shooting_mode in ("M", "专业", "A", "S") else "手机自动模式"
        return "运动相机" if kind == "运动相机" else "微单／相机"

    @property
    def device_model(self) -> str:
        return self.primary.model if self.primary else f"建议使用{self.suggested_device}（型号未指定）"

    @property
    def confirmed_modes(self) -> tuple[str, ...]:
        return _modes(self.primary) if self.primary else ()

    @property
    def device_capabilities(self) -> tuple[str, ...]:
        if not self.primary:
            return ()
        raw = self.primary.facts.get("操作能力", "")
        values = re.split(r"[，,、;；/\n]+", raw)
        return tuple(dict.fromkeys(value.strip() for value in values if value.strip()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "carried": [_facts(i) for i in self.carried],
            "requested_primary_id": self.requested_primary_id,
            "primary_id": self.primary_id,
            "selected_ids": list(self.selected_ids),
            "suggested_device": self.suggested_device,
            "suggestions": list(self.suggestions),
            "reason": self.reason,
            "shooting_mode": self.shooting_mode,
            "experience_mode": self.experience_mode,
            "generated_by": self.generated_by,
            "device_type": self.device_type,
            "device_model": self.device_model,
            "device_capabilities": list(self.device_capabilities),
            "confirmed_modes": list(self.confirmed_modes),
        }
