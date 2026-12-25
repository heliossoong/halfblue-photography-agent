"""Model lookup for the equipment library. Lookups never add inventory items."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .gear import KINDS, GearItem, native_lens_matches, normalize_gear_model


@dataclass(frozen=True)
class CatalogSpec:
    key: str
    value: str
    source_url: str
    source_title: str
    source_kind: str


@dataclass(frozen=True)
class CatalogMatch:
    model: str
    kind: str
    specs: tuple[CatalogSpec, ...]
    brand: str = ""
    series: str = ""
    mount: str = ""
    aliases: tuple[str, ...] = ()


_CATEGORIES = dict(device="拍摄设备", lens="镜头", filter="滤镜", support="支撑", light="灯光")
_BRANDS = ("Apple", "小米", "华为", "OPPO", "vivo", "Canon", "Sony", "Nikon", "FUJIFILM",
           "DJI", "GoPro", "Godox", "NiSi", "Manfrotto")


def _category(value: str) -> str:
    name = _CATEGORIES.get(value, value)
    if name not in KINDS:
        raise ValueError("请选择有效的器材分类。")
    return name


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold().replace("α", "a").replace("+", "plus")
    return re.sub(r"[^\w]+|_", "", folded)


def _catalog():
    records = json.loads(Path(__file__).with_name("gear_catalog.json").read_text(encoding="utf-8"))
    entries = []
    for record in records:
        sources = record.get("spec_sources", {})
        specs = tuple(
            CatalogSpec(key, value, sources.get(key, record)["url"], sources.get(key, record)["source"], "official")
            for key, value in record["specs"].items()
        )
        model = normalize_gear_model(record["category"], record["model"])
        aliases = tuple(dict.fromkeys(_normalize(s) for s in (model, record["model"], *record["aliases"])))
        match = CatalogMatch(model, record["kind"], specs,
                             record.get("brand", ""), record.get("series", ""), record.get("mount", ""), aliases)
        entries.append((record["category"], match))
    return tuple(entries)


def _entries(category: str, *, kind: str = "", brand: str = "", series: str = "", mount: str = ""):
    family = _category(category)
    return (match for group, match in _catalog()
            if group == family and (not kind or match.kind == kind) and (not brand or match.brand == brand)
            and (not series or match.series == series) and (not mount or match.mount == mount))


def lookup_local(category: str, query: str, *, exact_only: bool = False, kind: str = "",
                 brand: str = "", series: str = "", mount: str = "") -> tuple[CatalogMatch, ...]:
    """An exact model/alias wins; a family prefix offers all matching variants."""
    term = _normalize(query)
    if not term:
        return ()
    exact, family = [], []
    for match in _entries(category, kind=kind, brand=brand, series=series, mount=mount):
        if term in match.aliases:
            exact.append(match)
        elif not exact_only and len(term) >= 2 and any(alias.startswith(term) for alias in match.aliases):
            family.append(match)
    return tuple(exact or family)



def common_models(category: str, *, kind: str = "", brand: str = "", series: str = "",
                  mount: str = "") -> tuple[CatalogMatch, ...]:
    return tuple(_entries(category, kind=kind, brand=brand, series=series, mount=mount))


def available_brands(category: str, *, kind: str = "") -> tuple[str, ...]:
    found = {match.brand for match in _entries(category, kind=kind) if match.brand}
    return tuple(brand for brand in _BRANDS if brand in found) + tuple(sorted(found.difference(_BRANDS)))


def available_series(category: str, *, kind: str = "", brand: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(match.series for match in _entries(category, kind=kind, brand=brand)
                               if match.series))


def available_mounts(brand: str = "") -> tuple[str, ...]:
    return tuple(dict.fromkeys(match.mount for match in common_models("镜头", brand=brand) if match.mount))


def matched_lens_models(choices: tuple[CatalogMatch, ...], cameras: tuple[GearItem, ...]) -> dict[str, bool]:
    """Map native matches to whether every compatible camera requires cropping."""
    matched = {}
    for lens in choices:
        specs = {spec.key: spec.value for spec in lens.specs}
        compatible = [camera for camera in cameras if native_lens_matches(camera, specs.get("卡口", ""))]
        if compatible:
            matched[lens.model] = "APS-C" in specs.get("镜头画幅", "") and all(
                "全画幅" in camera.facts.get("传感器", "") for camera in compatible
            )
    return matched
