"""Turns raw ThingSpeak entries into validated readings.

An invalid or missing value becomes None. It is never replaced by a guess.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

from . import config as c


@dataclass(frozen=True)
class Reading:
    at: datetime  # UTC
    temperature: float | None
    humidity: float | None
    water_sensor: float | None
    distance: float | None
    level: float | None
    has_data: bool  # at least one field held a number: the ESP32 is sending


def to_number(raw) -> float | None:
    """'23.4' -> 23.4; None, '', 'nan', 'inf' and text -> None."""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _in_range(value: float | None, limits: tuple[float, float]) -> float | None:
    return value if value is not None and limits[0] <= value <= limits[1] else None


def valid_distance(value: float | None) -> float | None:
    """0 is rejected too: an HC-SR04 reports 0 when no echo came back."""
    return value if value is not None and 0 < value <= c.TANK_HEIGHT_CM else None


def level_from_distance(distance: float) -> float:
    level = (c.TANK_HEIGHT_CM - distance) / c.TANK_HEIGHT_CM * 100
    return max(0.0, min(100.0, level))


def resolve_level(field5: float | None, distance: float | None) -> float | None:
    """Field 5 is used whenever Field 4 confirms that the measurement was valid.

    With an invalid distance, Field 5 cannot be trusted: a clamped formula turns a
    failed measurement into a believable 0% or 100%. If only Field 5 is missing,
    the same formula is applied to the real measured distance.
    """
    if distance is None:
        return None
    if field5 is None:
        return level_from_distance(distance)
    return _in_range(field5, (0.0, 100.0))


def parse_entry(entry: dict) -> Reading | None:
    """Returns None when the entry has no usable timestamp."""
    try:
        at = datetime.fromisoformat(str(entry["created_at"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)

    fields = (
        c.FIELD_TEMPERATURE,
        c.FIELD_HUMIDITY,
        c.FIELD_WATER_SENSOR,
        c.FIELD_DISTANCE,
        c.FIELD_LEVEL,
    )
    temperature, humidity, water, distance, level = (to_number(entry.get(f)) for f in fields)
    has_data = any(v is not None for v in (temperature, humidity, water, distance, level))
    distance = valid_distance(distance)
    return Reading(
        at=at.astimezone(timezone.utc),
        temperature=_in_range(temperature, c.TEMPERATURE_RANGE),
        humidity=_in_range(humidity, c.HUMIDITY_RANGE),
        water_sensor=_in_range(water, c.WATER_SENSOR_RANGE),
        distance=distance,
        level=resolve_level(level, distance),
        has_data=has_data,
    )


def parse_feed(entries: list[dict]) -> list[Reading]:
    """Parsed readings, oldest first."""
    readings = [parse_entry(e) for e in entries if isinstance(e, dict)]
    return sorted((r for r in readings if r), key=lambda r: r.at)


def level_status(level: float | None) -> str:
    if level is None:
        return "Invalid / No Reading"
    if level >= c.HIGH_LEVEL:
        return "High"
    if level <= c.LOW_LEVEL:
        return "Low"
    return "Normal"


def water_sensor_status(value: float | None) -> str:
    if value is None:
        return "Invalid / No Reading"
    if value > c.WATER_THRESHOLD:
        return "Possible Leak"
    if value > c.DRY_THRESHOLD:
        return "Water Detected"
    return "Dry"
