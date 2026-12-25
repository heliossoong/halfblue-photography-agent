"""Shared session weather for the navigation and the planning homepage."""

from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from html import escape
from math import floor
from zoneinfo import ZoneInfo

import streamlit as st

from .home_weather import SolarEvent, WeatherCity, WeatherSnapshot, next_solar_event

_SHENZHEN = WeatherCity("深圳", 22.54, 114.06)
_CARD_ICONS = {
    "solar": "wb_twilight",
    "uv": "wb_sunny",
    "precipitation": "water_drop",
    "visibility": "visibility",
}


@dataclass(frozen=True, slots=True)
class HomeWeatherView:
    city: WeatherCity | None
    snapshot: WeatherSnapshot | None
    message: str = ""
    mock: bool = False

def _header_summary(name: str, temperature: str = "", sky: str = "") -> None:
    summary = " ".join(
        f'<span class="home-weather-header-{field}">{escape(value)}</span>'
        for field, value in (("city", name), ("temperature", temperature), ("sky", sky))
        if value
    )
    st.html(
        '<div class="home-weather-header">'
        '<span class="home-weather-header-location" aria-hidden="true">location_on</span>'
        f'{summary}</div>'
    )


def _forecast_summary(city: WeatherCity, forecast: WeatherSnapshot) -> None:
    temperature = "暂无" if forecast.temperature_c is None else f"{forecast.temperature_c:.0f}°"
    _header_summary(f"{city.name} · 模拟", temperature, forecast.condition or "天气暂无")


def _mock_weather() -> WeatherSnapshot:
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    tomorrow = today + timedelta(days=1)
    observed_at = datetime.combine(today, time(16), zone)
    solar = tuple(
        SolarEvent(label, datetime.combine(day, at, zone))
        for day in (today, tomorrow)
        for label, at in (("日出", time(6, 41)), ("日落", time(17, 38)))
    )
    return WeatherSnapshot(
        24, "多云", observed_at, solar, is_day=True,
        uv_index=2, visibility_m=16000,
        daily_precipitation_mm=((today, 0), (today + timedelta(days=2), 23)),
        city_timezone=zone,
        hourly_uv_index=tuple(
            (observed_at.astimezone(timezone.utc) + timedelta(hours=hours), index)
            for hours, index in enumerate((1.0, 0.0, 0.0), start=1)
        ),
    )


def render_home_weather(header) -> HomeWeatherView:
    forecast = _mock_weather()
    with header:
        _forecast_summary(_SHENZHEN, forecast)
    return HomeWeatherView(_SHENZHEN, forecast, mock=True)


def _weather_card(
    kind: str, title: str, value: str = "暂无", detail: str = "", *,
    subtitle: str = "", track: str = "", detail_amount: str = "",
) -> str:
    secondary = f'<p class="home-weather-card-subtitle">{escape(subtitle)}</p>' if subtitle else ""
    footer = ""
    if detail:
        amount = f' <span class="home-weather-detail-amount">{escape(detail_amount)}</span>' if detail_amount else ""
        footer = f'<p class="home-weather-card-detail">{escape(detail)}{amount}</p>'
    return (
        f'<article class="home-weather-card" data-kind="{kind}">'
        '<h3 class="home-weather-card-title">'
        f'<span class="home-weather-card-icon" aria-hidden="true">{_CARD_ICONS[kind]}</span>'
        f'{escape(title)}</h3><p class="home-weather-card-value">{escape(value)}</p>'
        f'{secondary}{track}{footer}</article>'
    )


def _solar_times_on(snapshot: WeatherSnapshot, day: date) -> dict[str, datetime]:
    times = {}
    for event in snapshot.solar_events:
        local_time = event.at.astimezone(snapshot.city_timezone)
        if local_time.date() == day:
            times[event.label] = local_time
    return times


def _solar_curve(dawn: float, dusk: float, current: float) -> tuple[str, float]:
    horizon, peak, night = 32, 7, 56
    noon = (dawn + dusk) / 2
    noon_span = (dusk - dawn) / 2
    rise = -2 * min((night - horizon) / dawn, (horizon - peak) / noon_span)
    fall = 2 * min((night - horizon) / (160 - dusk), (horizon - peak) / noon_span)
    # Cubic control points keep time linear along x and the slopes continuous at the horizon.
    knots = ((0, night, 0), (dawn, horizon, rise), (noon, peak, 0), (dusk, horizon, fall), (160, night, 0))
    commands = [f"M -6 {night} H 0"]
    marker_y = night
    for (x1, y1, slope1), (x2, y2, slope2) in zip(knots, knots[1:]):
        third = (x2 - x1) / 3
        control1, control2 = y1 + slope1 * third, y2 - slope2 * third
        commands.append(f"C {x1 + third:.2f} {control1:.2f} {x2 - third:.2f} {control2:.2f} {x2:.2f} {y2}")
        if x1 <= current <= x2:
            t = (current - x1) / (x2 - x1)
            u = 1 - t
            marker_y = u**3 * y1 + 3 * u**2 * t * control1 + 3 * u * t**2 * control2 + t**3 * y2
    commands.append("H 166")
    return " ".join(commands), marker_y


def _solar_chart(snapshot: WeatherSnapshot, now: datetime) -> str:
    zone = snapshot.city_timezone
    local_now = now.astimezone(zone)
    today = local_now.date()
    times = _solar_times_on(snapshot, today)
    sunrise, sunset = times.get("日出"), times.get("日落")
    if sunrise is None or sunset is None:
        return ""
    start = datetime.combine(today, time.min, zone).astimezone(timezone.utc)
    end = datetime.combine(today + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    sunrise_utc, sunset_utc = sunrise.astimezone(timezone.utc), sunset.astimezone(timezone.utc)
    if not start < sunrise_utc < sunset_utc < end:
        return ""

    def position(instant: datetime) -> float:
        return 160 * (instant.astimezone(timezone.utc) - start) / (end - start)

    marker_x = position(now)
    curve, marker_y = _solar_curve(position(sunrise), position(sunset), marker_x)
    marker_point = f'x1="{marker_x:.2f}" y1="{marker_y:.2f}" x2="{marker_x:.2f}" y2="{marker_y:.2f}"'
    # A round, non-scaling stroke at one point stays circular as the chart stretches.
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" class="home-weather-solar-chart" viewBox="-6 0 172 64" '
        'width="172" height="64" preserveAspectRatio="none">'
        '<defs>'
        '<linearGradient id="solar-curve-tone" x1="0" y1="0" x2="0" y2="64" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#d5d5d5"/>'
        '<stop offset="0.5" stop-color="#a8a8a8"/>'
        '<stop offset="1" stop-color="#737373"/>'
        '</linearGradient>'
        '</defs>'
        f'<path class="home-weather-solar-curve" d="{curve}" fill="none" stroke="url(#solar-curve-tone)" '
        'stroke-width="3" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
        '<line class="home-weather-solar-horizon" x1="-6" x2="166" y1="32" y2="32" stroke="#bdbdbd" '
        'stroke-width="0.75" stroke-opacity="0.88" vector-effect="non-scaling-stroke"/>'
        f'<line {marker_point} stroke="#d6d6d6" stroke-width="10.55" '
        'stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
        f'<line class="home-weather-solar-marker" {marker_point} stroke="#747474" stroke-width="8.65" '
        'stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
        '</svg>'
    )


def _solar_card(snapshot: WeatherSnapshot, now: datetime) -> str:
    chart = _solar_chart(snapshot, now)
    if chart:
        # Streamlit's HTML sanitizer removes SVG nodes and permits image data URLs.
        source = b64encode(chart.encode()).decode("ascii")
        local_now = now.astimezone(snapshot.city_timezone)
        chart = (
            f'<img class="home-weather-solar-chart" src="data:image/svg+xml;base64,{source}" '
            f'alt="太阳轨迹与地平线，圆点标记当地时间 {local_now:%H:%M}">'
        )
    upcoming = next_solar_event(snapshot, now)
    if upcoming is None:
        return _weather_card("solar", "日出日落", track=chart)
    upcoming_time = upcoming.at.astimezone(snapshot.city_timezone)
    times = _solar_times_on(snapshot, upcoming_time.date())
    companion = "日出" if upcoming.label == "日落" else "日落"
    detail = f"{companion} {times[companion]:%H:%M}" if companion in times else ""
    return _weather_card("solar", upcoming.label, upcoming_time.strftime("%H:%M"), detail, track=chart)


def _weather_amount(value: float, divisor: float = 1) -> str:
    scaled = value / divisor
    return "<0.1" if 0 < scaled < 0.1 else f"{scaled:.1f}".removesuffix(".0")


def render_home_weather_cards(view: HomeWeatherView) -> None:
    snapshot = view.snapshot
    cards = [
        _weather_card("solar", "日出日落"),
        _weather_card("uv", "紫外线指数"),
        _weather_card("precipitation", "降水", subtitle="今日"),
        _weather_card("visibility", "能见度"),
    ]
    if snapshot is not None:
        solar_now = datetime.now(snapshot.city_timezone)
        now = snapshot.observed_at if view.mock and snapshot.observed_at else solar_now
        cards[0] = _solar_card(snapshot, solar_now)
        if snapshot.uv_index is not None:
            uv = floor(snapshot.uv_index + 0.5)
            level = ("低", "中等", "高", "很高", "极高")[sum(uv >= edge for edge in (3, 6, 8, 11))]
            track = (
                '<div class="home-weather-card-track" aria-hidden="true" '
                f'style="--weather-marker:{min(uv, 11) / 11:.2%}"></div>'
            )
            cards[1] = _weather_card(
                "uv", "紫外线指数", str(uv), snapshot.uv_trend_after(now), subtitle=level, track=track,
            )
        precipitation = snapshot.precipitation_for_date(now.date())
        next_precipitation = snapshot.next_precipitation_after(now.date())
        rain_detail = "暂无后续降水预报"
        rain_amount = ""
        if next_precipitation is not None:
            next_day, amount = next_precipitation
            weekday = "一二三四五六日"[next_day.weekday()]
            rain_detail = f"预计接下来的周{weekday}会有"
            rain_amount = f"{_weather_amount(amount)} 毫米。"
        rain_value = f"{_weather_amount(precipitation)} 毫米" if precipitation is not None else "暂无"
        cards[2] = _weather_card(
            "precipitation", "降水", rain_value, rain_detail, subtitle="今日", detail_amount=rain_amount,
        )
        if snapshot.visibility_m is not None:
            level = ("较差", "一般", "良好", "非常好")[
                sum(snapshot.visibility_m >= threshold for threshold in (1000, 5000, 10000))
            ]
            cards[3] = _weather_card(
                "visibility", "能见度", f"{_weather_amount(snapshot.visibility_m, 1000)} 公里", f"视野{level}。",
            )

    status = f'<p class="home-weather-cards-status">{escape(view.message)}</p>' if view.message else ""
    st.html(
        '<section class="home-weather-cards" aria-label="天气卡片">'
        f'{status}<div class="home-weather-cards-grid">{"".join(cards)}</div></section>'
    )
