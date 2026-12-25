"""Map references that users can choose as the starting point of a trip."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, fields
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class OriginPlace:
    place_id: str
    name: str
    address: str
    latitude: float
    longitude: float
    coordinate_system: str
    map_url: str

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip() or not isinstance(self.address, str):
            raise ValueError("地图地点名称或地址无效。")
        if (type(self.latitude) not in (int, float) or not -90 <= self.latitude <= 90
                or type(self.longitude) not in (int, float) or not -180 <= self.longitude <= 180):
            raise ValueError("地图地点坐标无效。")
        if not isinstance(self.place_id, str) or not isinstance(self.map_url, str):
            raise ValueError("地图地点标识无效。")
        link = urlsplit(self.map_url)
        if self.coordinate_system == "WGS84":
            object_path = self.place_id.removeprefix("osm:")
            valid = (self.place_id.startswith("osm:") and re.fullmatch(r"(?:node|way|relation)/[1-9]\d*", object_path)
                     and link.netloc == "www.openstreetmap.org" and link.path == f"/{object_path}")
        elif self.coordinate_system == "GCJ-02":
            valid = (re.fullmatch(r"amap:[A-Za-z0-9]+", self.place_id) and link.netloc == "uri.amap.com"
                     and link.path == "/marker")
        else:
            valid = False
        if link.scheme != "https" or not valid:
            raise ValueError("地图地点来源或链接无效。")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> OriginPlace:
        if not isinstance(data, dict):
            raise ValueError("地图地点记录无效。")
        try:
            return cls(**{field.name: data[field.name] for field in fields(cls)})
        except KeyError as exc:
            raise ValueError("地图地点记录不完整。") from exc


def _search_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\s·・()]", "", normalized).removeprefix("深圳市")


@lru_cache(maxsize=1)
def _catalog() -> tuple[tuple[OriginPlace, tuple[str, ...]], ...]:
    data = json.loads(Path(__file__).with_name("verified_places.json").read_text(encoding="utf-8"))
    rows = [*data["origins"].items(), *((row["name"], row) for row in data["places"].values())]
    entries = []
    for name, row in rows:
        object_path = urlsplit(row["map_url"]).path.lstrip("/")
        lat, lon = row["latitude"], row["longitude"]
        map_url = f'{row["map_url"]}?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}'
        address = row.get("address", "深圳市")
        place = OriginPlace(f"osm:{object_path}", name, address, lat, lon, "WGS84", map_url)
        terms = [name, *row.get("aliases", ()), name.split("·")[-1]]
        if "address" in row:
            terms.append(address)
        entries.append((place, tuple(_search_text(term) for term in terms)))
    return tuple(entries)


def search_local_origins(query: str) -> tuple[OriginPlace, ...]:
    """Return distinct confirmed map objects. An incomplete label can match several."""
    needle = _search_text(query)
    if not needle:
        return ()
    matches = []
    for place, terms in _catalog():
        ranks = [0 if term == needle else 1 if term.startswith(needle) else 2 for term in terms if needle in term]
        if ranks:
            matches.append((min(ranks), place))
    matches.sort(key=lambda match: match[0])
    return tuple(place for _, place in matches[:5])
