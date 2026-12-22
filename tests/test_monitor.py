"""Automatic checks of the rules. The values here are test inputs only; the
dashboard and the monitor never use them."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import monitor
from water_monitor import alerts, telegram, thingspeak
from water_monitor.readings import parse_entry, water_sensor_status

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def entry(seconds=0, level=50.0, water=0, distance=None, **extra):
    if distance is None:
        distance = 16.5 * (1 - level / 100) or 0.01
    at = (T0 + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"created_at": at, "field1": "22.5", "field2": "55", "field3": str(water),
            "field4": str(distance), "field5": str(level)} | extra


def run(state, *entries, now=None):
    """Processes entries as one monitor run and returns the kinds of new messages."""
    readings = [parse_entry(e) for e in entries]
    before = len(state["outbox"])
    alerts.process(state, readings, now or readings[-1].at + timedelta(seconds=5))
    return [m["kind"] for m in state["outbox"][before:]]


def test_field_mapping():
    r = parse_entry({"created_at": "2026-01-01T12:00:00Z", "field1": "21", "field2": "44",
                     "field3": "7", "field4": "3.3", "field5": "80"})
    assert (r.temperature, r.humidity, r.water_sensor, r.distance, r.level) == (21, 44, 7, 3.3, 80)


@pytest.mark.parametrize("distance", ["-1", "0", "16.6", "400", "nan", "", None])
def test_invalid_distance_gives_no_level(distance):
    r = parse_entry(entry() | {"field4": distance, "field5": "0"})
    assert r.distance is None and r.level is None and r.has_data


def test_level_validation():
    assert parse_entry(entry(field5="120")).level is None
    assert parse_entry(entry() | {"field5": None, "field4": "8.25"}).level == pytest.approx(50)


def test_water_sensor_status():
    assert [water_sensor_status(v) for v in (0, 10, 11, 50, 51, None)] == [
        "Dry", "Dry", "Water Detected", "Water Detected", "Possible Leak", "Invalid / No Reading"]


@pytest.mark.parametrize("values, expected", [
    ({"level": 80}, ["high_level"]), ({"level": 79.9}, []),
    ({"level": 30}, ["low_level"]), ({"level": 30.1}, []),
    ({"water": 51}, ["possible_leak"]), ({"water": 50}, []),
])
def test_thresholds(values, expected):
    assert run(alerts.new_state(), entry(**values)) == expected


def test_alert_not_repeated_until_back_to_normal():
    s = alerts.new_state()
    assert run(s, entry(0, 85)) == ["high_level"]
    assert run(s, entry(20, 86)) == []
    assert run(s, entry(40, 79.5)) == []  # inside the re-arm margin
    assert run(s, entry(60, 81)) == []
    assert run(s, entry(80, 70)) == []
    assert run(s, entry(100, 80)) == ["high_level"]


def test_invalid_reading_does_not_rearm():
    s = alerts.new_state()
    run(s, entry(0, 20))
    assert run(s, entry(20, distance=-1), entry(40, 20)) == []


def test_short_leak_between_runs_is_reported_once():
    s = alerts.new_state()
    run(s, entry(0))
    assert run(s, entry(20, water=300), entry(40), entry(60, water=300), entry(80)) == ["possible_leak"]
    assert "back to normal" in s["outbox"][-1]["text"]
    assert not s["active"]["possible_leak"]


def test_first_run_ignores_old_history():
    assert run(alerts.new_state(), entry(0, 90), entry(20, 50)) == []


def test_connection_lost_and_restored():
    s = alerts.new_state()
    first = entry(0)
    assert run(s, first, now=T0 + timedelta(seconds=120)) == []
    assert run(s, first, now=T0 + timedelta(seconds=121)) == ["connection_lost"]
    assert run(s, first, now=T0 + timedelta(seconds=900)) == []
    empty = {"created_at": "2026-01-01T12:15:00Z", "field1": None}
    assert run(s, first, empty) == []  # an entry without values is not valid data
    assert run(s, first, entry(1000)) == ["connection_restored"]
    assert run(s, entry(1020)) == []


def test_empty_channel():
    s = alerts.new_state()
    alerts.process(s, [], T0)
    assert s == alerts.new_state()


class Response:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        return self.body


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    """Replaces the two web services and returns a function that runs the monitor."""
    for name in ("TIMEZONE", "STALE_AFTER_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TOKEN-VALUE")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setenv("THINGSPEAK_CHANNEL_ID", "1")
    monkeypatch.setenv("THINGSPEAK_READ_API_KEY", "KEY-VALUE")
    monkeypatch.setattr(thingspeak.time, "sleep", lambda s: None)
    path = tmp_path / "state.json"
    monkeypatch.setattr(sys, "argv", ["monitor.py", "--state", str(path)])

    def go(feeds, telegram_status=200):
        sent = []

        def get(*args, **kwargs):
            if isinstance(feeds, Exception):
                raise feeds
            return Response(200, feeds if feeds == -1 else {"feeds": feeds})

        def post(url, json, timeout):
            if telegram_status == 200:
                sent.append(json["text"])
            return Response(telegram_status, {"ok": telegram_status == 200})

        monkeypatch.setattr(thingspeak.requests, "get", get)
        monkeypatch.setattr(telegram.requests, "post", post)
        return monitor.main(), sent, json.loads(path.read_text())

    return go


def now_entry(level):
    return entry(level=level) | {"created_at": datetime.now(timezone.utc).isoformat()}


def test_state_survives_restart(cloud):
    code, sent, _ = cloud([now_entry(85)])
    assert code == 0 and len(sent) == 1 and sent[0].startswith("⚠️ HIGH WATER LEVEL ALERT")
    assert cloud([now_entry(86)])[:2] == (0, [])


def test_failed_telegram_message_is_retried(cloud):
    code, sent, state = cloud([now_entry(85)], telegram_status=500)
    assert code == 1 and sent == [] and len(state["outbox"]) == 1
    code, sent, state = cloud([now_entry(85)])
    assert code == 0 and len(sent) == 1 and state["outbox"] == []


def test_thingspeak_outage_is_not_an_esp32_alert_and_hides_key(cloud, capsys):
    error = requests.ConnectionError("https://api.thingspeak.com/?api_key=KEY-VALUE")
    assert cloud(error)[:2] == (0, [])
    assert "KEY-VALUE" not in capsys.readouterr().out


def test_wrong_read_key_fails_visibly(cloud):
    assert cloud(-1)[0] == 1
