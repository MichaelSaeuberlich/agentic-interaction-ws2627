"""toolbox: the functions the model can call, plus their descriptions for the model."""
import datetime
import json
import re
import uuid
from pathlib import Path
from urllib.parse import quote

import requests

TIMEOUT_SECONDS = 10
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

# Appointments created by the agent are written here (one JSON line each). The mock data
# under DATA_BASE_URL stay untouched; calendar lookups never read this file.
EVENTS_FILE = Path(__file__).resolve().parent.parent / "var" / "calendar.jsonl"

# THE single place that defines which tools are irreversible. The approval step in loop.py
# looks at this set and nowhere else.
IRREVERSIBLE_TOOLS = frozenset({"create_event"})

# This description is the only thing the model sees of the tool.
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_calendar_day",
            "description": (
                "Returns all calendar appointments of one single day "
                "(title, start time, end time, location, all-day flag). "
                "Use it whenever the user asks what is scheduled on a specific date. "
                "Call it once per day; if the user asks about several days, call it for each day."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": (
                            "The day in the format YYYY-MM-DD, e.g. 2026-10-29. "
                            "Convert other formats such as 29.10.2026 yourself."
                        ),
                    }
                },
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": (
                "Returns the weather forecast for one city on one day: "
                "temperature in °C, condition, rain probability as a fraction between 0 and 1 (0.2 = 20 %), "
                "wind in km/h. Use it for questions about weather, rain or umbrellas. "
                "Data exists only for some days and cities; found=false means there is no data."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": (
                            "City key, lowercase with umlauts written out, "
                            "e.g. 'ulm' or 'muenchen' (for München/Munich)."
                        ),
                    },
                    "date": {
                        "type": "string",
                        "description": (
                            "The day in the format YYYY-MM-DD, e.g. 2026-10-29. "
                            "Convert other formats such as 29.10.2026 yourself."
                        ),
                    }
                },
                "required": ["city", "date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_train_connections",
            "description": (
                "Returns the train connections between two cities on one day: "
                "departure, arrival, changes, train name, price in EUR. "
                "Use it for questions about getting from one city to another. "
                "origin is where the trip starts. Data exists only for some routes and days; "
                "found=false means there is no data."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {
                        "type": "string",
                        "description": (
                            "City key, lowercase with umlauts written out, "
                            "e.g. 'ulm' or 'muenchen' (for München/Munich)."
                        ),
                    },
                    "destination": {
                        "type": "string",
                        "description": (
                            "City key, lowercase with umlauts written out, "
                            "e.g. 'ulm' or 'muenchen' (for München/Munich)."
                        ),
                    },
                    "date": {
                        "type": "string",
                        "description": (
                            "The day in the format YYYY-MM-DD, e.g. 2026-10-29. "
                            "Convert other formats such as 29.10.2026 yourself."
                        ),
                    }
                },
                "required": ["origin", "destination", "date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_context",
            "description": (
                "Returns the user's current date and time (now), their home city (home), "
                "quiet hours and hints. Call it when you need the user's starting point "
                "(e.g. 'How do I get to Munich?' without a start city) or the current time "
                "(e.g. 'today', 'next train')."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_event",
            "description": (
                "Creates a new appointment in the user's calendar (for example a buffer, a "
                "block of time or a meeting). This is a real and permanent action. Use it only "
                "when the user explicitly asks to add, block or schedule something. "
                "Returns created=true and the stored appointment on success."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": (
                            "The day in the format YYYY-MM-DD, e.g. 2026-10-29. "
                            "Convert other formats such as 29.10.2026 yourself."
                        ),
                    },
                    "start": {
                        "type": "string",
                        "description": "Start time in 24-hour format HH:MM, e.g. 17:00.",
                    },
                    "end": {
                        "type": "string",
                        "description": (
                            "End time in 24-hour format HH:MM on the same day, later than start. "
                            "If the user names a duration, calculate it (17:00 + 1 hour = 18:00)."
                        ),
                    },
                    "title": {
                        "type": "string",
                        "description": "Short title of the appointment, e.g. 'Buffer'.",
                    },
                    "location": {
                        "type": "string",
                        "description": "Optional location. Leave it out if the user named none.",
                    },
                },
                "required": ["date", "start", "end", "title"],
            },
        },
    },
]

# helper function
def _valid_date(date) -> bool:
    # Strict check: fromisoformat alone also accepts forms like 20261029.
    try:
        return datetime.date.fromisoformat(date).isoformat() == date
    except (TypeError, ValueError):
        return False


def _valid_time(value) -> bool:
    # Strict HH:MM (24 h, zero-padded), so that comparing two times as strings is correct.
    return isinstance(value, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value) is not None


def _fetch_json(url: str, meta: dict) -> dict:
    """GET a JSON file. Always returns a dict, never raises. 404 = no data."""
    try:
        response = requests.get(url, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        return {**meta, "error": f"request failed: {exc}"}
    if response.status_code == 404:
        return {**meta, "found": False,
                "message": "No data for this request. Do not estimate or guess values."}
    if response.status_code != 200:
        return {**meta, "error": f"unexpected HTTP status {response.status_code}"}
    try:
        return response.json()
    except ValueError:
        return {**meta, "error": "response is not valid JSON"}


def _city_key(city) -> str:
    # "München" -> "muenchen"; the model may send any spelling.
    return str(city).strip().lower().translate(_UMLAUTS)


# tool call functions
def get_calendar_day(data_base_url: str, date: str) -> dict:
    """Fetch the appointments of one day. Always returns a dict and never raises."""
    meta = {"date": date}
    if not _valid_date(date):
        return {**meta, "error": "invalid date, expected format YYYY-MM-DD"}
    url = f"{data_base_url}/calendar/{date}.json"
    return _fetch_json(url, meta)


def get_weather(data_base_url: str, city: str, date: str) -> dict:
    meta = {"city": city, "date": date}
    if not _valid_date(date):
        return {**meta, "error": "invalid date, expected format YYYY-MM-DD"}
    url = f"{data_base_url}/weather/{quote(_city_key(city), safe='')}/{date}.json"
    return _fetch_json(url, meta)


def get_train_connections(data_base_url: str, origin: str, destination: str, date: str) -> dict:
    meta = {"origin": origin, "destination": destination, "date": date}
    if not _valid_date(date):
        return {**meta, "error": "invalid date, expected format YYYY-MM-DD"}
    o, d = quote(_city_key(origin), safe=""), quote(_city_key(destination), safe="")
    return _fetch_json(f"{data_base_url}/transit/{o}/{d}/{date}.json", meta)


def get_context(data_base_url: str) -> dict:
    return _fetch_json(f"{data_base_url}/context.json", {})


# --- create_event (irreversible) -------------------------------------------------------

def _check_event(date, start, end, title, location=None) -> str | None:
    """Return an error text if the appointment is unusable, otherwise None."""
    if not _valid_date(date):
        return "invalid date, expected format YYYY-MM-DD"
    if not (_valid_time(start) and _valid_time(end)):
        return "invalid time, expected 24-hour format HH:MM"
    if end <= start:
        return "end must be later than start on the same day"
    if not isinstance(title, str) or not title.strip():
        return "title must not be empty"
    if location is not None and not isinstance(location, str):
        return "location must be text"
    return None


# Checks that run BEFORE the user is asked: there is nothing to approve if the call is invalid.
ARGUMENT_CHECKS = {"create_event": _check_event}


def check_arguments(name: str, args: dict) -> str | None:
    check = ARGUMENT_CHECKS.get(name)
    if check is None:
        return None
    try:
        return check(**args)
    except TypeError as exc:  # missing or unexpected arguments
        return f"invalid arguments: {exc}"


def create_event(data_base_url: str, date, start, end, title, location=None) -> dict:
    """Append one appointment to var/calendar.jsonl. Always returns a dict and never raises."""
    error = _check_event(date, start, end, title, location)
    if error:
        return {"error": error}
    # Same fields as the appointments in the mock data.
    event = {
        "id": f"local-{uuid.uuid4().hex[:8]}",
        "date": date,
        "start": start,
        "end": end,
        "all_day": False,
        "title": title.strip(),
        "location": location.strip() if location and location.strip() else None,
    }
    try:
        EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with EVENTS_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    except OSError as exc:
        return {"error": f"could not write the calendar file: {exc}"}
    return {"created": True, "event": event}