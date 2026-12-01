"""
purpleair_lilaq - Get, clean, correct, and plot PurpleAir air quality data.

Example:
    from purpleair_lilaq import PurpleAirClient, to_dataframe, clean_history

    pa = PurpleAirClient()
    df = clean_history(to_dataframe(pa.get_history(12345, start, end)))
"""

from .aqi import (
    PM25_BREAKPOINTS,
    aqi_category,
    pm25_to_aqi,
    pm25_to_aqi_and_category,
)
from .client import PurpleAirClient, PurpleAirError
from .data import (
    add_aqi_column,
    add_corrected_column,
    check_channels,
    clean_history,
    correct_pm25,
    daily_average,
    save_csv,
    to_dataframe,
)
from .plotting import AQI_COLORS, map_sensors, plot_history

__version__ = "0.1.0"

__all__ = [
    "PM25_BREAKPOINTS",
    "AQI_COLORS",
    "PurpleAirClient",
    "PurpleAirError",
    "add_aqi_column",
    "add_corrected_column",
    "aqi_category",
    "check_channels",
    "clean_history",
    "correct_pm25",
    "daily_average",
    "map_sensors",
    "plot_history",
    "pm25_to_aqi",
    "pm25_to_aqi_and_category",
    "save_csv",
    "to_dataframe",
]
