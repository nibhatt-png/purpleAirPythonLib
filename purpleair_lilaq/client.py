"""
client.py - Talk to the PurpleAir API.

Set your API key once in the terminal before running Python:
    export PURPLEAIR_API_KEY="your-read-key-here"     (Mac)
    setx PURPLEAIR_API_KEY "your-read-key-here"       (Windows, then reopen terminal)

Then:
    from client import PurpleAirClient
    pa = PurpleAirClient()
    print(pa.get_sensor(12345))

Caching (on by default):
  - Current readings (get_sensor, get_sensors, sensors_near) are remembered
    for a few minutes, so asking again right away is free.
  - History (get_history) is saved to disk one sensor-day per file.
    Next time, only the days you don't have yet are downloaded.
    Saved in ~/.purpleair_lilaq_cache  (pa.clear_cache() deletes it)
"""

import copy
import json
import math
import os
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

# Days are split at midnight LA time
LOCAL_TZ = ZoneInfo("America/Los_Angeles")

# The most days PurpleAir lets you ask for in one history request,
# for each averaging period (minutes). Long ranges are split into pieces.
# Based on PurpleAir's API documentation - double-check there if a long
# request ever fails.
MAX_DAYS_PER_REQUEST = {0: 2, 10: 3, 30: 7, 60: 14, 360: 90, 1440: 365}

# Only save a day to disk once it's at least this many days old,
# so late uploads from sensors aren't missed.
SAVE_AFTER_DAYS = 2


class PurpleAirError(Exception):
    """Raised when the PurpleAir API returns an error."""


class PurpleAirClient:
    BASE_URL = "https://api.purpleair.com/v1"

    def __init__(self, api_key=None, timeout=30, cache=True, cache_minutes=5,
                 cache_dir=None):
        """
        api_key        - your PurpleAir READ key (or set PURPLEAIR_API_KEY)
        cache          - False turns off all caching
        cache_minutes  - how long current readings are remembered
        cache_dir      - where history is saved (default ~/.purpleair_lilaq_cache)
        """
        # Use the key passed in, or fall back to the environment variable
        self.api_key = api_key or os.getenv("PURPLEAIR_API_KEY")
        if not self.api_key:
            raise PurpleAirError(
                "No API key found. Pass api_key=... or set PURPLEAIR_API_KEY."
            )
        self.timeout = timeout

        self.use_cache = cache
        self.cache_minutes = cache_minutes
        self.cache_dir = Path(cache_dir or Path.home() / ".purpleair_lilaq_cache")
        self._memory = {}   # short-term cache: request -> (time saved, answer)

    # ---------- private helper: every request goes through here ----------

    def _get(self, path, params=None):
        url = f"{self.BASE_URL}{path}"
        headers = {"X-API-Key": self.api_key}

        try:
            response = requests.get(
                url, headers=headers, params=params, timeout=self.timeout
            )
        except requests.RequestException as e:
            raise PurpleAirError(f"Could not reach PurpleAir: {e}") from e

        if response.status_code != 200:
            # PurpleAir sends back JSON like {"error": "...", "description": "..."}
            try:
                body = response.json()
                message = f"{body.get('error')}: {body.get('description')}"
            except ValueError:
                message = response.text
            raise PurpleAirError(f"HTTP {response.status_code} - {message}")

        return response.json()

    # ---------- cache 1: remember current readings for a few minutes ----------

    def _get_recent(self, path, params):
        """Like _get, but reuses an answer from the last few minutes."""
        if not self.use_cache or self.cache_minutes <= 0:
            return self._get(path, params)

        key = (path, tuple(sorted(params.items())))
        saved = self._memory.get(key)
        if saved and time.time() - saved[0] < self.cache_minutes * 60:
            return copy.deepcopy(saved[1])          # fresh enough - no request

        answer = self._get(path, params)
        self._memory[key] = (time.time(), answer)
        return copy.deepcopy(answer)

    # ---------- public functions ----------

    def get_sensor(self, sensor_index, fields=None):
        """
        Current data for one sensor.
        Returns a dict like {"name": ..., "pm2.5": ..., "humidity": ...}.
        """
        params = {}
        if fields:
            params["fields"] = ",".join(fields)
        data = self._get_recent(f"/sensors/{sensor_index}", params)
        return data["sensor"]

    def get_sensors(
        self,
        nwlat,
        nwlng,
        selat,
        selng,
        fields=("name", "latitude", "longitude", "pm2.5", "humidity"),
        location_type=0,
        max_age=3600,
    ):
        """
        All sensors inside a box (northwest corner -> southeast corner).
        location_type=0 means outdoor sensors only.
        max_age=3600 skips sensors that haven't reported in the last hour.
        Returns the raw response with "fields" and "data" lists.
        """
        params = {
            "fields": ",".join(fields),
            "nwlat": nwlat,
            "nwlng": nwlng,
            "selat": selat,
            "selng": selng,
            "location_type": location_type,
            "max_age": max_age,
        }
        return self._get_recent("/sensors", params)

    def sensors_near(self, lat, lon, radius_km=5, **kwargs):
        """
        Sensors around one point, e.g. the lab.
        Builds a square box radius_km out in each direction and calls get_sensors.
        Any extra options (fields=..., max_age=...) are passed along to get_sensors.
        """
        # 1 degree of latitude is about 111 km everywhere.
        # 1 degree of longitude gets shorter the further you are from the equator.
        lat_step = radius_km / 111.0
        lon_step = radius_km / (111.0 * math.cos(math.radians(lat)))
        return self.get_sensors(
            nwlat=lat + lat_step,
            nwlng=lon - lon_step,
            selat=lat - lat_step,
            selng=lon + lon_step,
            **kwargs,
        )

    def get_history(
        self,
        sensor_index,
        start,
        end,
        fields=("pm2.5_atm", "humidity", "temperature"),
        average=60,
    ):
        """
        Past readings for one sensor.
        start / end can be datetime objects or Unix timestamps.
        average is in minutes: 0 (raw), 10, 30, 60, 360, 1440, ...
        Returns {"fields": [...], "data": [...]} like PurpleAir does.

        With caching on, each finished day is saved to disk, and only
        days that aren't saved yet are downloaded from PurpleAir.
        """
        fields = list(fields)
        start_ts, end_ts = _to_unix(start), _to_unix(end)

        if self.use_cache:
            rows = self._history_with_cache(sensor_index, start_ts, end_ts,
                                            fields, average)
        else:
            rows = self._download_history(sensor_index, start_ts, end_ts,
                                          fields, average)

        # Keep only the requested time range, sorted by time
        rows = [r for r in rows if start_ts <= r["time_stamp"] < end_ts]
        rows.sort(key=lambda r: r["time_stamp"])

        out_fields = ["time_stamp"] + [f for f in fields if f != "time_stamp"]
        return {
            "sensor_index": sensor_index,
            "fields": out_fields,
            "data": [[r.get(f) for f in out_fields] for r in rows],
        }

    # ---------- cache 2: history saved one sensor-day per file ----------

    def _history_with_cache(self, sensor_index, start_ts, end_ts, fields, average):
        folder = self._history_folder(sensor_index, fields, average)
        newest_to_save = datetime.now(LOCAL_TZ).date() - timedelta(days=SAVE_AFTER_DAYS)

        # 1. Which days are already saved, and which are missing?
        rows_by_day = {}
        missing = []
        for day in _days_between(_local_date(start_ts), _local_date(end_ts - 1)):
            saved = _load_day(folder, day)
            if saved is None:
                missing.append(day)
            else:
                rows_by_day[day] = saved

        # 2. Download only the missing days (in as few requests as possible).
        #    One day less than the limit, so a 25-hour daylight-saving day
        #    can't push a chunk over it.
        max_days = max(MAX_DAYS_PER_REQUEST.get(average, 14) - 1, 1)
        for chunk in _group_days(missing, max_days):
            rows = self._download_history(
                sensor_index, _day_start(chunk[0]),
                _day_start(chunk[-1] + timedelta(days=1)), fields, average,
            )
            # 3. Split the download into days, and save the finished ones
            new_days = {day: [] for day in chunk}
            for row in rows:
                day = _local_date(row["time_stamp"])
                if day in new_days:
                    new_days[day].append(row)
            for day, day_rows in new_days.items():
                rows_by_day[day] = day_rows
                if day <= newest_to_save:
                    _save_day(folder, day, day_rows)

        return [row for day in sorted(rows_by_day) for row in rows_by_day[day]]

    def _download_history(self, sensor_index, start_ts, end_ts, fields, average):
        """Ask PurpleAir for history; returns a list of {field: value} rows."""
        max_seconds = MAX_DAYS_PER_REQUEST.get(average, 14) * 86400
        rows = []
        piece_start = start_ts
        while piece_start < end_ts:                  # split long ranges
            piece_end = min(piece_start + max_seconds, end_ts)
            params = {
                "start_timestamp": piece_start,
                "end_timestamp": piece_end,
                "average": average,
                "fields": ",".join(fields),
            }
            answer = self._get(f"/sensors/{sensor_index}/history", params)
            rows += [dict(zip(answer["fields"], r)) for r in answer["data"]]
            piece_start = piece_end
        return rows

    def _history_folder(self, sensor_index, fields, average):
        fields_name = "+".join(sorted(fields))
        return self.cache_dir / "history" / str(sensor_index) / f"avg{average}" / fields_name

    # ---------- cache controls ----------

    def clear_cache(self):
        """Delete all saved history and forget remembered readings."""
        self._memory.clear()
        shutil.rmtree(self.cache_dir, ignore_errors=True)
        print(f"Cache cleared ({self.cache_dir})")

    def cache_info(self):
        """Show how much history is saved on disk."""
        files = list(self.cache_dir.glob("history/**/*.json"))
        size_mb = sum(f.stat().st_size for f in files) / 1_000_000
        sensors = {f.relative_to(self.cache_dir / "history").parts[0] for f in files}
        print(f"{len(files)} sensor-days saved for {len(sensors)} sensor(s), "
              f"{size_mb:.2f} MB in {self.cache_dir}")
        return {"days": len(files), "sensors": len(sensors), "mb": round(size_mb, 2)}


# ---------- small helpers ----------

def _to_unix(value):
    """Turn a datetime into Unix seconds; leave numbers alone."""
    if isinstance(value, datetime):
        return int(value.timestamp())
    return int(value)


def _local_date(unix_seconds):
    """Which LA calendar day a timestamp falls on."""
    return datetime.fromtimestamp(unix_seconds, LOCAL_TZ).date()


def _day_start(day):
    """Unix time of midnight (LA) at the start of a day."""
    return int(datetime(day.year, day.month, day.day, tzinfo=LOCAL_TZ).timestamp())


def _days_between(first, last):
    day = first
    while day <= last:
        yield day
        day += timedelta(days=1)


def _group_days(days, max_days):
    """Group missing days into runs of back-to-back days, max_days long at most."""
    groups = []
    for day in days:
        if (groups and day - groups[-1][-1] == timedelta(days=1)
                and len(groups[-1]) < max_days):
            groups[-1].append(day)
        else:
            groups.append([day])
    return groups


def _load_day(folder, day):
    path = folder / f"{day.isoformat()}.json"
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


def _save_day(folder, day, rows):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day.isoformat()}.json"
    temp = path.with_suffix(".tmp")
    with open(temp, "w") as f:
        json.dump(rows, f)
    os.replace(temp, path)     # so a crash never leaves a half-written file


if __name__ == "__main__":
    # Quick check - replace 12345 with a real sensor index (from the PurpleAir map URL)
    pa = PurpleAirClient()
    print(pa.get_sensor(12345, fields=["name", "pm2.5", "humidity"]))