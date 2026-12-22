"""Read-only ThingSpeak client."""

from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

from .readings import Reading, parse_feed

BASE_URL = "https://api.thingspeak.com"
TIMEOUT_S = 15
# ThingSpeak may serve requests for more than 100 entries from a cache several
# minutes old. Live requests stay below that so that fresh data never looks stale.
LIVE_RESULTS = 90
MAX_RESULTS = 8000


class ThingSpeakError(Exception):
    """`transient` is True when trying again later may work."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


def fetch(
    channel_id: str,
    read_key: str = "",
    *,
    results: int = LIVE_RESULTS,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[Reading]:
    """Readings, oldest first. An empty channel gives an empty list."""
    if not channel_id.isdigit():
        raise ThingSpeakError("The ThingSpeak channel ID must contain digits only.")

    params: dict[str, str | int] = {"results": min(results, MAX_RESULTS)}
    if read_key:
        params["api_key"] = read_key
    for name, moment in (("start", start), ("end", end)):
        if moment is not None:
            params[name] = moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    response = _get(f"{BASE_URL}/channels/{channel_id}/feeds.json", params)
    try:
        payload = response.json()
    except ValueError:
        raise ThingSpeakError("ThingSpeak sent an unreadable response.", transient=True) from None
    # ThingSpeak answers a bare -1 when a private channel's key is wrong.
    if not isinstance(payload, dict) or not isinstance(payload.get("feeds"), list):
        raise ThingSpeakError("ThingSpeak refused the request. Check the channel ID and Read API Key.")
    return parse_feed(payload["feeds"])


def _get(url: str, params: dict) -> requests.Response:
    """One retry for network and server errors.

    Messages never include the exception text, because it contains the URL and
    therefore the API key.
    """
    problem = ""
    for attempt in range(2):
        if attempt:
            time.sleep(2)
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT_S)
        except requests.RequestException as exc:
            problem = f"Could not reach ThingSpeak ({type(exc).__name__})."
            continue
        if response.status_code == 200:
            return response
        if response.status_code == 429:
            raise ThingSpeakError("ThingSpeak rate limit reached. Trying again shortly.", transient=True)
        if response.status_code < 500:
            raise ThingSpeakError(
                f"ThingSpeak refused the request (HTTP {response.status_code}). "
                "Check the channel ID and Read API Key."
            )
        problem = f"ThingSpeak server error (HTTP {response.status_code})."
    raise ThingSpeakError(problem, transient=True)
