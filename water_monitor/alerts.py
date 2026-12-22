"""Alert rules and the state that prevents repeated notifications.

Each condition is either active or not. Only the change from inactive to active
creates a message. The state is a plain dict, saved as JSON between runs.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo

from . import config as c
from .readings import Reading

HIGH, LOW, LEAK, LOST = "high_level", "low_level", "possible_leak", "connection_lost"
# An undelivered message is retried on later runs, but not forever.
OUTBOX_MAX_AGE = timedelta(hours=6)

MESSAGES = {
    HIGH: (
        "⚠️ HIGH WATER LEVEL ALERT\n\n"
        f"The water level has reached {c.HIGH_LEVEL:g}%.\n\n"
        "Please turn on the manual pump to drain the upper tank."
    ),
    LOW: (
        "🔴 LOW WATER LEVEL ALERT\n\n"
        f"The water level has dropped to {c.LOW_LEVEL:g}% or below.\n\n"
        "Please check the tank and verify the pump operation."
    ),
    LEAK: (
        "🚨 POSSIBLE WATER LEAK DETECTED\n\n"
        "The water sensor has detected water.\n\n"
        "Please inspect the tank and surrounding pipes."
    ),
    LOST: (
        "📡 ESP32 CONNECTION WARNING\n\n"
        "No new sensor data has been received.\n\n"
        "Please check the ESP32 power supply and Wi-Fi connection."
    ),
}
RESTORED = "✅ CONNECTION RESTORED\n\nThe ESP32 is sending sensor data again."


# Each check returns True (condition met), False (back to normal) or None (no
# valid reading, or inside the re-arm margin): None leaves the state unchanged.


def check_high(level: float | None) -> bool | None:
    if level is None:
        return None
    if level >= c.HIGH_LEVEL:
        return True
    return False if level < c.HIGH_LEVEL - c.LEVEL_REARM_MARGIN else None


def check_low(level: float | None) -> bool | None:
    if level is None:
        return None
    if level <= c.LOW_LEVEL:
        return True
    return False if level > c.LOW_LEVEL + c.LEVEL_REARM_MARGIN else None


def check_leak(value: float | None) -> bool | None:
    if value is None:
        return None
    if value > c.WATER_THRESHOLD:
        return True
    return False if value <= c.DRY_THRESHOLD else None


def new_state() -> dict:
    return {
        "version": 1,
        "active": {HIGH: False, LOW: False, LEAK: False, LOST: False},
        "last_data_at": None,  # newest entry already processed (UTC, ISO format)
        "outbox": [],  # messages created but not delivered yet
    }


def process(
    state: dict,
    readings: list[Reading],
    now: datetime,
    *,
    stale_after_s: int = c.STALE_AFTER_S,
    tz: tzinfo = timezone.utc,
) -> None:
    """Applies new readings to `state` and adds any resulting messages to its outbox.

    Every entry received since the previous run is checked, not only the newest,
    so a short leak between two runs is still reported. Each condition creates at
    most one message per run.
    """
    active = state["active"]
    data = [r for r in readings if r.has_data]
    last_at = datetime.fromisoformat(state["last_data_at"]) if state["last_data_at"] else None
    # On the very first run only the current reading counts, not old history.
    new = [r for r in data if r.at > last_at] if last_at else data[-1:]

    triggered: dict[str, str] = {}
    for r in new:
        level = f"{r.level:.1f}%" if r.level is not None else ""
        sensor = f"{r.water_sensor:g}" if r.water_sensor is not None else ""
        for key, result, detail in (
            (HIGH, check_high(r.level), f"Water level: {level}"),
            (LOW, check_low(r.level), f"Water level: {level}"),
            (LEAK, check_leak(r.water_sensor), f"Water sensor value: {sensor}"),
        ):
            if result is None:
                continue
            if result and not active[key]:
                triggered.setdefault(key, f"{detail}\nMeasured: {_format(r.at, tz)}")
            active[key] = result

    if new:
        last_at = new[-1].at
        state["last_data_at"] = last_at.isoformat()

    if last_at is not None:  # an empty channel has no connection to lose
        stale = (now - last_at).total_seconds() > stale_after_s
        if stale and not active[LOST]:
            triggered[LOST] = f"Last data: {_format(last_at, tz)}"
        elif active[LOST] and not stale:
            _queue(state, "connection_restored", f"{RESTORED}\n\nReceived: {_format(last_at, tz)}", now)
        active[LOST] = stale

    for key, detail in triggered.items():
        text = f"{MESSAGES[key]}\n\n{detail}"
        if key != LOST and not active[key]:
            text += "\nThe latest reading is back to normal."
        _queue(state, key, text, now)


def drop_expired(state: dict, now: datetime) -> int:
    """Removes undelivered messages that are too old to be useful."""
    keep = [m for m in state["outbox"] if now - datetime.fromisoformat(m["at"]) <= OUTBOX_MAX_AGE]
    dropped = len(state["outbox"]) - len(keep)
    state["outbox"] = keep
    return dropped


def _queue(state: dict, kind: str, text: str, now: datetime) -> None:
    state["outbox"].append({"kind": kind, "text": text, "at": now.isoformat()})


def _format(moment: datetime, tz: tzinfo) -> str:
    return moment.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S %Z")
