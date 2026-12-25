from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from math import floor, isfinite
@dataclass(frozen=True, slots=True)
class WeatherCity:
    name: str
    latitude: float
    longitude: float
    region: str = ""

    @property
    def display_name(self) -> str:
        if self.region and self.region.casefold() != self.name.casefold():
            return f"{self.name} · {self.region}"
        return self.name


@dataclass(frozen=True, slots=True)
class SolarEvent:
    label: str
    at: datetime


@dataclass(frozen=True, slots=True)
class WeatherSnapshot:
    temperature_c: float | None
    condition: str | None
    observed_at: datetime | None
    solar_events: tuple[SolarEvent, ...]
    is_day: bool | None = None
    uv_index: float | None = None
    visibility_m: float | None = None
    daily_precipitation_mm: tuple[tuple[date, float], ...] = ()
    city_timezone: tzinfo = timezone.utc
    hourly_uv_index: tuple[tuple[datetime, float], ...] = ()

    def precipitation_for_date(self, local_date: date) -> float | None:
        return next((amount for day, amount in self.daily_precipitation_mm if day == local_date), None)

    def next_precipitation_after(self, local_date: date) -> tuple[date, float] | None:
        """Return the first later city-local date with measurable precipitation."""

        future = (
            (day, amount) for day, amount in self.daily_precipitation_mm
            if day > local_date and amount > 0 and isfinite(amount)
        )
        return min(future, key=lambda forecast: forecast[0], default=None)

    def uv_trend_after(self, now: datetime) -> str:
        """Compare the current UV index with three complete forecast hours."""

        if now.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        current = _nonnegative_number(self.uv_index)
        if current is None:
            return ""
        hour = timedelta(hours=1)
        now_utc = now.astimezone(timezone.utc)
        forecasts = {end.astimezone(timezone.utc): value for end, value in self.hourly_uv_index}
        # Each forecast value is the average of the hour before its timestamp.
        first_end = min((end for end in forecasts if hour <= end - now_utc < 2 * hour), default=None)
        if first_end is None:
            return ""
        values = [floor(current + 0.5)]
        for step in range(3):
            value = _nonnegative_number(forecasts.get(first_end + step * hour))
            if value is None:
                return ""
            values.append(floor(value + 0.5))

        changes = [after - before for before, after in zip(values, values[1:])]
        if max(changes) <= 0 and min(changes) < 0:
            return "接下来将持续降低。"
        if min(changes) >= 0 and max(changes) > 0:
            return "接下来将持续升高。"
        if max(values) < 3:
            return "接下来持续较低。"
        if not any(changes):
            return "接下来将保持稳定。"
        return "接下来会有波动。"


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if isfinite(value) else None
    except OverflowError:
        return None


def _nonnegative_number(value: object) -> float | None:
    number = _number(value)
    return number if number is not None and number >= 0 else None


def next_solar_event(snapshot: WeatherSnapshot, now: datetime | None = None) -> SolarEvent | None:
    """Return the next strictly future event. The supplied clock must be timezone-aware."""

    now = now if now is not None else datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    now_utc = now.astimezone(timezone.utc)
    future = (event for event in snapshot.solar_events if event.at.astimezone(timezone.utc) > now_utc)
    return min(future, key=lambda event: event.at.astimezone(timezone.utc), default=None)
