"""Typed restoration of the two offline plans."""
from __future__ import annotations

import math
from dataclasses import fields, is_dataclass, replace
from datetime import date, datetime
from functools import lru_cache
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from .gear import GearPlan
from .models import PlaceCandidate, PlanCard, PlanningInput, ShootContext, TrialFeedback, ValidationError
from .origin_places import OriginPlace
# Only typed application data goes into browser history. Uploaded files,
# request headers, credentials and raw service responses have no entry here.
_VERSION_TYPES = {
    "date_comparison": dict[str, str],
    "planning_input": PlanningInput,
    "candidates": list[PlaceCandidate],
    "context": ShootContext,
    "base_context": ShootContext,
    "plan": PlanCard,
    "candidate_plans": dict[str, tuple[PlanCard, ShootContext]],
    "revision_summary": str,
    "revision_requests": tuple[str, ...],
    "trial_feedback": TrialFeedback,
}


@lru_cache(maxsize=None)
def _field_types(model_type):
    # GearPlan is a forward reference imported under TYPE_CHECKING in models.py.
    return get_type_hints(model_type, localns={"GearPlan": GearPlan})


def _read(value, expected):
    """Decode the closed schema above. Data from storage never selects a type."""
    args = get_args(expected)
    origin = get_origin(expected)
    if origin is UnionType and type(None) in args:
        return None if value is None else _read(value, args[0])
    if expected in (date, datetime):
        return expected.fromisoformat(value)
    if expected is OriginPlace:
        return OriginPlace.from_dict(value)
    if is_dataclass(expected):
        if not isinstance(value, dict):
            raise TypeError
        hints = _field_types(expected)
        kwargs = {f.name: _read(value[f.name], hints[f.name]) for f in fields(expected) if f.name in value}
        return expected(**kwargs)
    if origin in (tuple, list):
        if not isinstance(value, (list, tuple)):
            raise TypeError
        if len(args) > 1 and args[-1] is not Ellipsis:
            if len(value) != len(args):
                raise ValueError
            return tuple(_read(item, kind) for item, kind in zip(value, args))
        return origin(_read(item, args[0]) for item in value)
    if origin is dict:
        if not isinstance(value, dict):
            raise TypeError
        key_type, item_type = args
        return {_read(key, key_type): _read(item, item_type) for key, item in value.items()}
    if expected is float and type(value) in (int, float) and math.isfinite(value):
        return float(value)
    if type(value) is not expected or (expected is float and not math.isfinite(value)):
        raise TypeError
    return value


def load_input(data: dict) -> PlanningInput:
    try:
        model = _read(data, PlanningInput)
        if model.origin_place is not None and model.origin_place.name != model.location_text.strip():
            model = replace(model, origin_place=None)
        gear = model.gear_plan
        if gear:
            ids = {item.id for item in gear.carried}
            if not set(gear.selected_ids) <= ids or (gear.primary_id and gear.primary_id not in ids):
                raise ValidationError("历史计划的设备记录不完整。")
        return model
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValidationError("拍摄输入记录无法读取。") from exc


def _load_version(payload):
    if not isinstance(payload, dict):
        raise TypeError
    state = {key: _read(payload[key], kind) for key, kind in _VERSION_TYPES.items()
             if key in payload and key != "planning_input"}
    state["planning_input"] = load_input(payload["planning_input"])
    plan, candidates, context = (state[key] for key in ("plan", "candidates", "context"))
    for place in candidates:
        place.validate()
    plan.validate(candidates)
    previews = state.setdefault("candidate_plans", {})
    for key, (alternative, _) in previews.items():
        alternative.validate(candidates)
        if alternative.recommended_candidate_id != key or key not in plan.candidate_ids:
            raise ValueError
    previews[plan.recommended_candidate_id] = (plan, context)
    state.setdefault("date_comparison", {})
    state.setdefault("base_context", context)
    state.setdefault("date_comparison", {})
    return state


def restore_plan(snapshot: dict) -> dict:
    """Build a complete state patch before the caller replaces its current plan."""
    try:
        if not isinstance(snapshot, dict) or snapshot.get("schema", 1) != 1:
            raise ValueError
        state = _load_version(snapshot)
        mode, use_dify = _read(snapshot["plan_settings"], tuple[str, bool])
        if mode != "Mock 演示" or use_dify:
            raise ValueError
        state["plan_settings"] = (mode, use_dify)
        history = snapshot.get("revision_history", [])
        if not isinstance(history, list):
            raise ValueError
        state["revision_history"] = [_load_version(version) for version in history]
        return state
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValidationError("这份历史计划的数据不完整，无法恢复。") from exc
