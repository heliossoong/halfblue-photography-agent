from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from .origin_places import OriginPlace

if TYPE_CHECKING:
    from .gear import GearPlan


RESPONSE_TONES = ("专业可靠", "亲和友善", "简练直白")


class ValidationError(ValueError):
    """Raised when an application data contract is invalid."""


def shenzhen_today() -> date:
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


@dataclass(frozen=True)
class PlanningInput:
    location_text: str
    target_date: date
    radius_km: float
    device_type: str
    device_model: str
    device_capabilities: tuple[str, ...]
    photography_level: str
    response_mode: str
    goal_text: str
    reference_image_name: str | None = None
    experience_mode: str | None = None
    gear_plan: GearPlan | None = None
    archived_replay: bool = False
    response_tone: str = RESPONSE_TONES[0]
    origin_place: OriginPlace | None = None
    candidate_dates: tuple[date, ...] = ()

    def __post_init__(self):
        if self.candidate_dates and (
            len(self.candidate_dates) > 8 or self.target_date not in self.candidate_dates
            or tuple(sorted(set(self.candidate_dates))) != self.candidate_dates
        ):
            raise ValidationError("请重新选择本次可用的拍摄日期。")

@dataclass(frozen=True)
class PlaceCandidate:
    candidate_id: str
    provider_id: str
    name: str
    address: str
    latitude: float
    longitude: float
    distance_km: float | None
    category: str
    source: str
    pending_checks: tuple[str, ...] = field(default_factory=tuple)

    @property
    def display_name(self) -> str:
        if self.candidate_id.startswith("mock:"):
            return re.sub(r"^演示地点\s*[A-Z]+\s*[：:]\s*(?=\S)", "", self.name)
        return self.name

    def validate(self) -> None:
        if not self.candidate_id or not self.provider_id:
            raise ValidationError("地点候选缺少可追溯 ID。")
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValidationError("地点候选坐标无效。")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["pending_checks"] = list(self.pending_checks)
        return payload


@dataclass(frozen=True)
class ShootContext:
    sunset_time: datetime
    recommended_start: datetime
    recommended_end: datetime
    sunset_azimuth_deg: float
    cloud_cover_total_pct: int | None
    cloud_cover_low_pct: int | None
    cloud_cover_mid_pct: int | None
    cloud_cover_high_pct: int | None
    precipitation_probability_pct: int | None
    visibility_m: int | None
    wind_speed_kmh: float | None
    source: str
    fetched_at: datetime
    uncertainty_notes: tuple[str, ...] = field(default_factory=tuple)
    weather_code: int | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in ("sunset_time", "recommended_start", "recommended_end", "fetched_at"):
            payload[key] = payload[key].isoformat()
        payload["uncertainty_notes"] = list(self.uncertainty_notes)
        return payload


@dataclass(frozen=True)
class PlanCard:
    goal_interpretation: str
    candidate_ids: tuple[str, ...]
    recommended_candidate_id: str
    timing: str
    operation_steps: tuple[str, ...]
    device_settings: tuple[str, ...]
    fallback_plan: str
    sources: tuple[str, ...]
    uncertainty_notes: tuple[str, ...]
    generated_by: str
    window_reason: str = ""

    def validate(self, candidates: list[PlaceCandidate]) -> None:
        real_ids = {candidate.candidate_id for candidate in candidates}
        if len(set(self.candidate_ids)) != len(self.candidate_ids):
            raise ValidationError("计划卡不能重复引用同一地点。")
        if not 1 <= len(self.candidate_ids) <= 3:
            raise ValidationError("计划卡须引用一至三个不同的地点候选。")
        if not set(self.candidate_ids).issubset(real_ids):
            raise ValidationError("计划卡引用了 Data/API 层未返回的地点。")
        if self.recommended_candidate_id not in set(self.candidate_ids):
            raise ValidationError("推荐地点不在候选列表中。")
        if not self.operation_steps or not self.device_settings:
            raise ValidationError("计划卡缺少可执行步骤或设备设置。")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if not self.window_reason:
            payload.pop("window_reason")
        for key in ("candidate_ids", "operation_steps", "device_settings", "sources", "uncertainty_notes"):
            payload[key] = list(payload[key])
        return payload


@dataclass(frozen=True)
class TrialFeedback:
    observation: str
    adjustments: tuple[str, ...]
    verification: str
    confidence: str
    generated_by: str

    def validate(self) -> None:
        if not 1 <= len(self.adjustments) <= 2:
            raise ValidationError("试拍反馈必须包含一至两项优先调整。")
        if not self.verification.strip():
            raise ValidationError("试拍反馈缺少下一张照片的验证方法。")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["adjustments"] = list(payload["adjustments"])
        return payload
