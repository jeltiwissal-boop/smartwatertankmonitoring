"""Independent Telegram monitor. Runs once per call; GitHub Actions calls it on a schedule.

    python monitor.py          check ThingSpeak and send any due notifications
    python monitor.py --test   send a test message and stop

Settings come from environment variables (GitHub Actions secrets), see README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from water_monitor import alerts, config, thingspeak
from water_monitor.telegram import TelegramError, send_message

REQUIRED = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "THINGSPEAK_CHANNEL_ID")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default


def load_state(path: Path) -> dict:
    if not path.exists():
        print("No saved alert state: first run.")
        return alerts.new_state()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        state = alerts.new_state()
        state["active"].update({k: bool(saved["active"][k]) for k in state["active"]})
        state["last_data_at"] = saved["last_data_at"]
        if state["last_data_at"]:
            datetime.fromisoformat(state["last_data_at"])
        state["outbox"] = [{k: str(m[k]) for k in ("kind", "text", "at")} for m in saved["outbox"]]
        return state
    except (ValueError, KeyError, TypeError):
        print("::warning::The saved alert state is unreadable. Starting from an empty state.")
        return alerts.new_state()


def save_state(path: Path, state: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def fetch_readings(state: dict) -> list:
    channel, key = env("THINGSPEAK_CHANNEL_ID"), env("THINGSPEAK_READ_API_KEY")
    readings = thingspeak.fetch(channel, key)
    last = state["last_data_at"]
    # GitHub can run late. If more entries arrived than one live request holds,
    # get the older ones too.
    if last and readings and readings[0].at > datetime.fromisoformat(last):
        older = thingspeak.fetch(channel, key, results=1500)
        merged = {r.at: r for r in older} | {r.at: r for r in readings}
        readings = [merged[at] for at in sorted(merged)]
    return readings


def deliver(state: dict, path: Path) -> bool:
    """Sends queued messages in order. Undelivered ones stay queued for the next run."""
    while state["outbox"]:
        message = state["outbox"][0]
        try:
            send_message(env("TELEGRAM_BOT_TOKEN"), env("TELEGRAM_CHAT_ID"), message["text"])
        except TelegramError as exc:
            print(f"::error::'{message['kind']}' was not delivered and will be retried. {exc}")
            return False
        print(f"Sent: {message['kind']}")
        state["outbox"].pop(0)
        save_state(path, state)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Smart water tank Telegram monitor")
    parser.add_argument("--test", action="store_true", help="send a test message and stop")
    parser.add_argument("--state", type=Path, default=Path("alert_state.json"))
    args = parser.parse_args()

    if args.test:
        try:
            send_message(
                env("TELEGRAM_BOT_TOKEN"),
                env("TELEGRAM_CHAT_ID"),
                "🔔 TEST MESSAGE\n\nTelegram notifications for the Smart Water Tank "
                "Monitoring System are configured correctly.",
            )
        except TelegramError as exc:
            print(f"::error::Test message not delivered. {exc}")
            return 1
        print("Test message sent.")
        return 0

    missing = [name for name in REQUIRED if not env(name)]
    if len(missing) == len(REQUIRED):
        print("::notice::Not configured yet. Add the repository secrets described in README.md.")
        return 0
    if missing:
        print(f"::error::Missing repository secrets: {', '.join(missing)}")
        return 1

    try:
        tz = ZoneInfo(env("TIMEZONE", "UTC"))
        stale_after = int(env("STALE_AFTER_SECONDS", str(config.STALE_AFTER_S)))
    except (KeyError, ValueError):  # ZoneInfoNotFoundError is a KeyError
        print("::error::TIMEZONE or STALE_AFTER_SECONDS is not valid. See README.md.")
        return 1

    state = load_state(args.state)
    fetch_error = None
    try:
        readings = fetch_readings(state)
    except thingspeak.ThingSpeakError as exc:
        # ThingSpeak being unreachable says nothing about the ESP32: no alert.
        fetch_error = exc
        print(f"::{'warning' if exc.transient else 'error'}::{exc}")
    else:
        if not readings:
            print("::notice::The ThingSpeak channel has no entries.")
        alerts.process(state, readings, datetime.now(timezone.utc), stale_after_s=stale_after, tz=tz)
        active = [name for name, on in state["active"].items() if on]
        print(f"Last data: {state['last_data_at']}. Active conditions: {', '.join(active) or 'none'}.")

    if dropped := alerts.drop_expired(state, datetime.now(timezone.utc)):
        print(f"::warning::{dropped} undelivered message(s) expired.")
    save_state(args.state, state)
    delivered = deliver(state, args.state)
    return 0 if delivered and (fetch_error is None or fetch_error.transient) else 1


if __name__ == "__main__":
    sys.exit(main())
