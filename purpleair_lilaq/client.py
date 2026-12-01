"""
purpleair_lilaq.client - Talk to the PurpleAir API.

Set your API key once in the terminal before running Python:
    export PURPLEAIR_API_KEY="your-read-key-here"     (Mac)
    setx PURPLEAIR_API_KEY "your-read-key-here"       (Windows, then reopen terminal)

Then:
    from purpleair_lilaq import PurpleAirClient
    pa = PurpleAirClient()
    print(pa.get_sensor(12345))
"""

import math
import os
from datetime import datetime

import requests


class PurpleAirError(Exception):
    """Raised when the PurpleAir API returns an error."""


class PurpleAirClient:
    BASE_URL = "https://api.purpleair.com/v1"

    def __init__(self, api_key=None, timeout=30):
        # Use the key passed in, or fall back to the environment variable
        self.api_key = api_key or os.getenv("PURPLEAIR_API_KEY")
        if not self.api_key:
            raise PurpleAirError(
                "No API key found. Pass api_key=... or set PURPLEAIR_API_KEY."
            )
        self.timeout = timeout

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

    # ---------- public functions ----------

    def get_sensor(self, sensor_index, fields=None):
        """
        Current data for one sensor.
        Returns a dict like {"name": ..., "pm2.5": ..., "humidity": ...}.
        """
        params = {}
        if fields:
            params["fields"] = ",".join(fields)
        data = self._get(f"/sensors/{sensor_index}", params)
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
        return self._get("/sensors", params)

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
        Note: the data may NOT come back in time order - sort it afterwards.
        """
        params = {
            "start_timestamp": _to_unix(start),
            "end_timestamp": _to_unix(end),
            "average": average,
            "fields": ",".join(fields),
        }
        return self._get(f"/sensors/{sensor_index}/history", params)


def _to_unix(value):
    """Turn a datetime into Unix seconds; leave numbers alone."""
    if isinstance(value, datetime):
        return int(value.timestamp())
    return int(value)


if __name__ == "__main__":
    # Quick check - replace 12345 with a real sensor index (from the PurpleAir map URL)
    pa = PurpleAirClient()
    print(pa.get_sensor(12345, fields=["name", "pm2.5", "humidity"]))