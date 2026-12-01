"""
purpleair_lilaq.data - Turn PurpleAir responses into clean pandas tables.

Example:
    from purpleair_lilaq import PurpleAirClient
    from purpleair_lilaq import to_dataframe, clean_history, add_aqi_column

    pa = PurpleAirClient()
    raw = pa.get_history(12345, start, end)
    df = clean_history(to_dataframe(raw))
    df = add_aqi_column(df, pm25_column="pm2.5_atm")
"""

import pandas as pd

from .aqi import pm25_to_aqi, aqi_category


def to_dataframe(response):
    """
    PurpleAir sends data as two lists:
        "fields": ["sensor_index", "name", "pm2.5"]          <- column names
        "data":   [[123, "Lab", 7.2], [456, "Park", 9.8]]    <- rows
    This puts them together into a pandas table.
    """
    return pd.DataFrame(response["data"], columns=response["fields"])


def clean_history(df):
    """
    Get history data ready to plot:
      1. Turn "time_stamp" (Unix seconds) into real dates
      2. Sort by time  <- this fixes zigzag lines in plots
      3. Renumber the rows 0, 1, 2, ...
    """
    df = df.copy()
    df["time_stamp"] = pd.to_datetime(df["time_stamp"], unit="s", utc=True)
    df["time_stamp"] = df["time_stamp"].dt.tz_convert("America/Los_Angeles")
    df = df.sort_values("time_stamp").reset_index(drop=True)
    return df


def add_aqi_column(df, pm25_column="pm2.5"):
    """
    Add two new columns to the table:
      "aqi"      - the AQI number for each row
      "category" - "Good", "Moderate", ...
    Use pm25_column="pm2.5_atm" for history data.
    """
    df = df.copy()
    df["aqi"] = df[pm25_column].apply(pm25_to_aqi)
    df["category"] = df["aqi"].apply(aqi_category)
    return df


def daily_average(df, pm25_column="pm2.5_atm", min_hours=18):
    """
    One row per day: the 24-hour average PM2.5 and its AQI.
    (Official PM2.5 AQI is based on a 24-hour average.)
    Use clean_history() first so "time_stamp" is a real date.

    "hours" counts how many hours of the day had data.
    A day with fewer than min_hours (EPA uses 18 of 24) is marked
    complete=False, because its average may not be trustworthy.
    """
    df = df.set_index("time_stamp")
    daily = pd.DataFrame({
        "pm25_avg": df[pm25_column].resample("D").mean().round(1),
        "hours": df[pm25_column].resample("h").count().gt(0).resample("D").sum(),
    })
    daily["complete"] = daily["hours"] >= min_hours
    daily["aqi"] = daily["pm25_avg"].apply(pm25_to_aqi)
    daily["category"] = daily["aqi"].apply(aqi_category)
    daily.index = daily.index.date
    daily.index.name = "date"
    return daily.reset_index()


def check_channels(df, a_column="pm2.5_atm_a", b_column="pm2.5_atm_b", max_percent=70):
    """
    Each PurpleAir sensor has two laser counters, A and B.
    If they disagree a lot, the reading is probably bad.

    A row is flagged as bad when the channels differ by MORE than
    5 µg/m³ AND by MORE than max_percent.
      max_percent=70 for hourly data  (Barkjohn et al. 2022)
      max_percent=61 for daily data   (Barkjohn et al. 2021)

    Adds columns:
      "pm25_ab_avg"    - average of A and B
      "channels_agree" - True = good reading, False = drop it
    To get these fields, ask for them:
      pa.get_history(..., fields=["pm2.5_atm_a", "pm2.5_atm_b", "humidity"])
    """
    df = df.copy()
    a, b = df[a_column], df[b_column]
    avg = (a + b) / 2
    diff = (a - b).abs()
    percent_diff = (diff / avg.where(avg != 0)).fillna(0) * 100

    df["pm25_ab_avg"] = avg.round(1)
    df["channels_agree"] = ~((diff > 5) & (percent_diff > max_percent))
    return df


def correct_pm25(pm25_cf1, humidity):
    """
    EPA US-wide correction for one PurpleAir reading (Barkjohn et al. 2021):

        PM2.5 = 0.524 * PA_cf1 - 0.0862 * RH + 5.75

    pm25_cf1 - PurpleAir PM2.5 "cf_1" value (ideally the average of channels A and B)
    humidity - the PurpleAir's own humidity reading, in %

    - Missing or impossible humidity (outside 0-100%, e.g. the 255% glitch)
      is replaced with 50%, as the paper suggests.
    - Results below 0 are set to 0.
    - Returns None if pm25_cf1 is missing.
    - Built for normal air; less accurate in heavy wildfire smoke
      (raw cf_1 above about 570).
    """
    if pm25_cf1 is None or pd.isna(pm25_cf1):
        return None
    if humidity is None or pd.isna(humidity) or not 0 <= humidity <= 100:
        humidity = 50

    corrected = 0.524 * pm25_cf1 - 0.0862 * humidity + 5.75
    return round(max(corrected, 0.0), 1)


def add_corrected_column(df, a_column="pm2.5_cf_1_a", b_column="pm2.5_cf_1_b",
                         humidity_column="humidity"):
    """
    Add a "pm25_corrected" column using the EPA correction.
    Averages channels A and B first, like the paper does.

    To get these fields, ask for them:
      pa.get_history(..., fields=["pm2.5_cf_1_a", "pm2.5_cf_1_b", "humidity"])

    Then use the new column with the other functions, e.g.
      add_aqi_column(df, pm25_column="pm25_corrected")
    """
    df = df.copy()
    pa_cf1 = (df[a_column] + df[b_column]) / 2
    df["pm25_corrected"] = [
        correct_pm25(pm, rh) for pm, rh in zip(pa_cf1, df[humidity_column])
    ]
    return df


def save_csv(df, filename):
    """Save a table so it can be opened in Excel or shared."""
    df.to_csv(filename, index=False)
    print(f"Saved {len(df)} rows to {filename}")


if __name__ == "__main__":
    # Quick check with fake PurpleAir data (out of order on purpose)
    fake = {
        "fields": ["time_stamp", "pm2.5_atm"],
        "data": [[1790841600, 20.0], [1790838000, 4.5], [1790845200, 40.0]],
    }
    df = to_dataframe(fake)
    df = clean_history(df)
    df = add_aqi_column(df, pm25_column="pm2.5_atm")
    print(df)