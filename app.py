"""Smart Water Tank Monitoring System: Streamlit dashboard.

Shows real ThingSpeak readings only. Telegram alerts are sent by monitor.py on
GitHub Actions, so they do not depend on this app being open or awake.
"""

from __future__ import annotations

import hmac
import os
import time
from datetime import date, datetime, timedelta, timezone
from datetime import time as clock
from zoneinfo import ZoneInfo

import streamlit as st

from water_monitor import config as c
from water_monitor import history, thingspeak, ui
from water_monitor.readings import Reading
from water_monitor.telegram import TelegramError, send_message
from water_monitor.thingspeak import ThingSpeakError

MAX_DAYS = 7
RANGES = {"1 hour": 1, "6 hours": 6, "24 hours": 24, "3 days": 72, "7 days": 168, "Custom": None}

st.set_page_config(page_title="Smart Water Tank Monitoring", page_icon="💧", layout="wide")


# --- Settings ---------------------------------------------------------------


def secret(name: str, default: str = "") -> str:
    """Streamlit secrets first, then an environment variable of the same name."""
    try:
        value = str(st.secrets.get(name, "")).strip()
    except st.errors.StreamlitSecretNotFoundError:
        value = ""
    value = value or os.environ.get(name, "").strip()
    return default if not value or value.startswith(("YOUR_", "CHOOSE_")) else value


def viewer_timezone() -> ZoneInfo:
    for name in (st.context.timezone, secret("TIMEZONE")):
        try:
            if name:
                return ZoneInfo(name)
        except (KeyError, ValueError):
            pass
    return ZoneInfo("UTC")


CHANNEL = secret("THINGSPEAK_CHANNEL_ID")
READ_KEY = secret("THINGSPEAK_READ_API_KEY")
_stale = secret("STALE_AFTER_SECONDS")
STALE_AFTER_S = int(_stale) if _stale.isdigit() else c.STALE_AFTER_S
TZ = viewer_timezone()


# --- Data (cached for all visitors together, to limit ThingSpeak requests) ---


@st.cache_data(ttl=c.SEND_INTERVAL_S - 2, show_spinner=False)
def live_readings(channel: str, _key: str) -> list[Reading]:
    return thingspeak.fetch(channel, _key)


def _day(channel: str, key: str, day: date) -> list[Reading]:
    start = datetime.combine(day, clock.min, timezone.utc)
    return thingspeak.fetch(
        channel, key, results=thingspeak.MAX_RESULTS, start=start, end=start + timedelta(days=1)
    )


@st.cache_data(ttl=6 * 3600, max_entries=60, show_spinner=False)
def finished_day(channel: str, _key: str, day: date) -> list[Reading]:
    return _day(channel, _key, day)


@st.cache_data(ttl=300, max_entries=3, show_spinner=False)
def current_day(channel: str, _key: str, day: date) -> list[Reading]:
    return _day(channel, _key, day)


def readings_between(start: datetime, end: datetime) -> list[Reading]:
    """Loads one UTC day per request. One day at 20 s is about 4,320 entries,
    which stays below ThingSpeak's limit of 8,000 per request."""
    today = datetime.now(timezone.utc).date()
    day, last = start.astimezone(timezone.utc).date(), min(end.astimezone(timezone.utc).date(), today)
    found: list[Reading] = []
    while day <= last:
        load = current_day if day == today else finished_day
        found += load(CHANNEL, READ_KEY, day)
        day += timedelta(days=1)
    if last == today:
        found += live_readings(CHANNEL, READ_KEY)
    return [r for r in found if start <= r.at <= end]


# --- Live section -----------------------------------------------------------


def age_text(seconds: float) -> str:
    if seconds < 90:
        return f"{max(0, seconds):.0f} s ago"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min ago"
    if seconds < 172800:
        return f"{seconds / 3600:.0f} h ago"
    return f"{seconds / 86400:.0f} days ago"


@st.fragment(run_every=c.SEND_INTERVAL_S)
def live_section() -> None:
    refresh = f"On, every {c.SEND_INTERVAL_S} s"
    latest, stale, problem = None, False, ""
    try:
        with_data = [r for r in live_readings(CHANNEL, READ_KEY) if r.has_data]
    except ThingSpeakError as exc:
        problem = str(exc)
        label, color, last_update = "ThingSpeak unavailable", ui.ORANGE, "Not available"
    else:
        if with_data:
            latest = with_data[-1]
            age = (datetime.now(timezone.utc) - latest.at).total_seconds()
            stale = age > STALE_AFTER_S
            label, color = ("ESP32 offline", ui.RED) if stale else ("ESP32 online", ui.GREEN)
            last_update = f"{latest.at.astimezone(TZ):%d %b %Y, %H:%M:%S %Z} ({age_text(age)})"
        else:
            label, color, last_update = "No data in channel", ui.ORANGE, "None received"

    page = ui.status_bar(label, color, last_update, refresh)
    if problem:
        page += ui.note(f"{problem} No values are shown until data is available.", ui.ORANGE)
    elif latest is None:
        page += ui.note("The ThingSpeak channel has no sensor entries yet.", ui.ORANGE)
    elif stale:
        page += ui.note(
            "No new sensor data has been received. The values below are the last ones received, not current "
            "ones. Please check the ESP32 power supply and Wi-Fi connection.",
            ui.RED,
        )
    st.html(page + ui.overview(latest))

    current = latest if latest and not stale else None
    level = current.level if current else None
    sensor = current.water_sensor if current else None
    if level is not None and level >= c.HIGH_LEVEL:
        st.html(ui.note("High water level. Please turn on the manual pump to drain the upper tank.", ui.ORANGE))
    elif level is not None and level <= c.LOW_LEVEL:
        st.html(ui.note("Low water level. Please check the tank and verify the pump operation.", ui.RED))
    if sensor is not None and sensor > c.WATER_THRESHOLD:
        st.html(ui.note("Possible leak. Please inspect the tank and surrounding pipes.", ui.RED))

    st.subheader("Alert conditions")
    st.html(
        ui.rules(
            [
                ("High water level", f"Level ≥ {c.HIGH_LEVEL:g}%", None if level is None else level >= c.HIGH_LEVEL),
                ("Low water level", f"Level ≤ {c.LOW_LEVEL:g}%", None if level is None else level <= c.LOW_LEVEL),
                (
                    "Possible leak",
                    f"Water sensor > {c.WATER_THRESHOLD:g}",
                    None if sensor is None else sensor > c.WATER_THRESHOLD,
                ),
                (
                    "ESP32 connection lost",
                    f"No data for more than {STALE_AFTER_S} s",
                    None if latest is None else stale,
                ),
            ]
        )
    )


# --- History section --------------------------------------------------------


def chosen_range() -> tuple[datetime, datetime] | None:
    choice = st.segmented_control("Time range", list(RANGES), default="6 hours") or "6 hours"
    now = datetime.now(timezone.utc)
    if RANGES[choice]:
        return now - timedelta(hours=RANGES[choice]), now

    today = now.astimezone(TZ).date()
    picked = st.date_input(
        f"First and last day (up to {MAX_DAYS} days)", (today - timedelta(days=1), today), max_value=today
    )
    if not isinstance(picked, tuple) or len(picked) != 2:
        st.info("Select the last day of the range.")
        return None
    first, last = picked
    if (last - first).days >= MAX_DAYS:
        st.warning(f"Please select at most {MAX_DAYS} days.")
        return None
    return (
        datetime.combine(first, clock.min, TZ),
        min(datetime.combine(last + timedelta(days=1), clock.min, TZ), now.astimezone(TZ)),
    )


@st.fragment(run_every=60)
def history_section() -> None:
    st.subheader("Historical data")
    period = chosen_range()
    if period is None:
        return
    try:
        with st.spinner("Loading history from ThingSpeak..."):
            readings = readings_between(*period)
    except ThingSpeakError as exc:
        st.warning(f"History is not available. {exc}")
        return
    if not readings:
        st.info("ThingSpeak has no entries in this time range.")
        return

    frame = history.to_frame(readings, TZ)
    data, caption = history.for_plot(frame)
    st.caption(f"{len(frame):,} readings. {caption} Times are in {TZ.key}. Gaps mean missing or invalid data.")

    def chart(name: str, title: str, unit: str, digits: int, height: int = 290) -> None:
        if frame[name].notna().any():
            figure = history.line_chart(data[name], title, unit, digits, height)
            st.plotly_chart(figure, key=f"chart_{name}", theme=None, config={"displaylogo": False})
        else:
            st.info(f"{title}: no valid readings in this time range.")

    chart("level", "Water Level History", "%", 1, 340)
    left, right = st.columns(2)
    with left:
        chart("temperature", "Temperature History", " °C", 1)
        chart("water_sensor", "Water Sensor History", "", 0)
    with right:
        chart("humidity", "Humidity History", "%", 1)
        chart("distance", "Ultrasonic Distance History", " cm", 1)

    with st.expander("View as table"):
        table = frame.rename(columns=history.COLUMNS).iloc[::-1]
        table.index = table.index.tz_localize(None).rename("Time")
        st.dataframe(table.round(1))


# --- Telegram section -------------------------------------------------------


@st.cache_resource
def last_attempt() -> dict[str, float]:
    return {"at": 0.0}  # shared by all visitors


def telegram_section() -> None:
    token, chat_id, pin = (
        secret("TELEGRAM_BOT_TOKEN"),
        secret("TELEGRAM_CHAT_ID"),
        secret("DASHBOARD_ADMIN_PIN"),
    )
    st.subheader("Telegram notifications")
    st.write(
        "Alerts are sent by a separate scheduled monitor on GitHub Actions. "
        "It keeps working when this dashboard is closed."
    )
    if not (token and chat_id):
        st.info("The Telegram test is off: the bot token and chat ID are not in this app's secrets.")
        return
    if not pin:
        return
    with st.form("telegram_test", border=False):
        entered = st.text_input("Admin PIN", type="password")
        submitted = st.form_submit_button("Send test message")
    if not submitted:
        return
    attempt = last_attempt()
    if time.monotonic() - attempt["at"] < 15:
        st.warning("Please wait 15 seconds between attempts.")
        return
    attempt["at"] = time.monotonic()
    if not hmac.compare_digest(entered.encode(), pin.encode()):
        st.error("Wrong PIN.")
        return
    try:
        send_message(token, chat_id, "🔔 TEST MESSAGE\n\nThe dashboard can reach this Telegram chat.")
    except TelegramError as exc:
        st.error(str(exc))
    else:
        st.success("Test message sent. Check your phone.")


# --- Page -------------------------------------------------------------------

st.html(ui.STYLES)
st.html(ui.header())
if CHANNEL:
    live_section()
    history_section()
else:
    st.warning(
        "ThingSpeak is not configured. Add THINGSPEAK_CHANNEL_ID and THINGSPEAK_READ_API_KEY "
        "to this app's secrets. The steps are in README.md."
    )
telegram_section()
