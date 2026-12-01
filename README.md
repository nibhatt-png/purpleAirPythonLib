# purpleair-lilaq

Python helpers for getting, cleaning, and plotting [PurpleAir](https://www2.purpleair.com/) air quality data, made at the LILAQ Lab.

With a few lines of code you can:

- Get current and past PM2.5 readings from PurpleAir sensors
- Find all sensors near a location
- Turn PurpleAir responses into clean, time-sorted pandas tables
- Apply the EPA US-wide correction to raw PurpleAir PM2.5 (Barkjohn et al. 2021)
- Convert PM2.5 to the US EPA Air Quality Index (AQI)
- Flag bad readings and calculate daily averages
- Plot PM2.5 over time and map sensors colored by AQI

## Setup

**1. Install the package**

```bash
pip install git+https://github.com/nibhatt-png/purpleAirPythonLib.git
```

Or, to work on the code yourself:

```bash
git clone https://github.com/nibhatt-png/purpleAirPythonLib.git
cd purpleAirPythonLib
pip install -e .
```

This also installs what it needs (`requests`, `pandas`, `matplotlib`, `folium`).

**2. Requires Python 3.9 or newer.**

**3. Get a PurpleAir API key**

Sign up at [develop.purpleair.com](https://develop.purpleair.com/) and create a **read** key.

**4. Give the library your key**

The safest way is to store it on your computer so it never appears in your code:

```bash
export PURPLEAIR_API_KEY="your-read-key"        # Mac / Linux
setx PURPLEAIR_API_KEY "your-read-key"          # Windows (then reopen the terminal)
```

Or pass it in directly: `PurpleAirClient(api_key="your-read-key")`.

> ⚠️ Never push your API key to GitHub.

## Quick start

```python
from datetime import datetime, timedelta
from purpleair_lilaq import (PurpleAirClient, to_dataframe, clean_history,
                             add_aqi_column, add_corrected_column,
                             plot_history, map_sensors)

pa = PurpleAirClient()

# Map of sensors within 5 km of Claremont, colored by AQI
sensors = to_dataframe(pa.sensors_near(34.10, -117.71, radius_km=5))
map_sensors(sensors).save("map.html")

# Last 2 days of one sensor, plotted
end = datetime.now()
raw = pa.get_history(12345, end - timedelta(days=2), end)
df = clean_history(to_dataframe(raw))
df = add_aqi_column(df, pm25_column="pm2.5_atm")
plot_history(df)

# Same sensor, with the EPA correction applied
raw = pa.get_history(12345, end - timedelta(days=2), end,
                     fields=["pm2.5_cf_1_a", "pm2.5_cf_1_b", "humidity"])
df = add_corrected_column(clean_history(to_dataframe(raw)))
df = add_aqi_column(df, pm25_column="pm25_corrected")
```



Replace `12345` with a sensor index. It's the number in the URL when you click a sensor on the [PurpleAir map](https://map.purpleair.com/).

## Functions

Everything below can be imported straight from the package, e.g. `from purpleair_lilaq import correct_pm25`.

### `purpleair_lilaq.client`: getting data from PurpleAir

| Function | What it does |
|---|---|
| `PurpleAirClient(api_key=None)` | Sets up the connection. Uses `PURPLEAIR_API_KEY` if no key is given. |
| `get_sensor(sensor_index, fields=None)` | Current reading from one sensor |
| `get_sensors(nwlat, nwlng, selat, selng)` | All outdoor sensors inside a box (northwest corner to southeast corner) |
| `sensors_near(lat, lon, radius_km=5)` | All outdoor sensors in a square around one point |
| `get_history(sensor_index, start, end, average=60)` | Past readings. `start`/`end` can be datetimes. `average` is in minutes. |

### `purpleair_lilaq.data`: cleaning and correcting the data

| Function | What it does |
|---|---|
| `to_dataframe(response)` | Turns a PurpleAir response into a pandas DataFrame |
| `clean_history(df)` | Converts timestamps to dates (LA time) and sorts by time |
| `add_aqi_column(df, pm25_column="pm2.5")` | Adds `aqi` and `category` columns. Use `"pm2.5_atm"` for history data. |
| `daily_average(df)` | 24-hour average PM2.5 and AQI per day. Days with fewer than 18 hours of data are marked `complete=False`. |
| `check_channels(df)` | Flags readings where the sensor's A and B channels differ by more than 5 µg/m³ and more than 70% |
| `correct_pm25(pm25_cf1, humidity)` | EPA US-wide correction for one reading: `0.524 × PA_cf1 − 0.0862 × RH + 5.75`. Missing or impossible humidity is replaced with 50%; results below 0 become 0. |
| `add_corrected_column(df, a_column="pm2.5_cf_1_a", b_column="pm2.5_cf_1_b", humidity_column="humidity")` | Averages channels A and B, then adds a `pm25_corrected` column using `correct_pm25` |
| `save_csv(df, filename)` | Saves a table as a CSV file |

### `purpleair_lilaq.aqi`: AQI math

| Function | What it does |
|---|---|
| `pm25_to_aqi(pm25)` | PM2.5 (µg/m³) to AQI number, e.g. `20` → `71` |
| `aqi_category(aqi)` | AQI number to category, e.g. `71` → `"Moderate"` |
| `pm25_to_aqi_and_category(pm25)` | Both at once, e.g. `20` → `(71, "Moderate")` |

Uses the EPA PM2.5 breakpoints updated in 2024.

### `purpleair_lilaq.plotting`: charts and maps

| Function | What it does |
|---|---|
| `plot_history(df, save_as=None)` | Line chart of PM2.5 over time with AQI color bands |
| `map_sensors(df)` | Folium map with each sensor colored by AQI |

## Notes

- **PurpleAir uses points.** Each request costs points from your account, and history requests cost more. Test with short date ranges first.
- **Raw PurpleAir PM2.5 reads high** compared with regulatory monitors, especially in humid conditions. Use `add_corrected_column` to apply the EPA correction. It needs the `cf_1` channels and humidity in your request:
  `pa.get_history(..., fields=["pm2.5_cf_1_a", "pm2.5_cf_1_b", "humidity"])`
- **The correction is built for normal air.** It is less accurate in heavy wildfire smoke (raw `cf_1` above about 570 µg/m³).
- **Checking A/B channels** needs those fields in your request:
  `pa.get_history(..., fields=["pm2.5_atm_a", "pm2.5_atm_b"])`

## Testing

Copy `.env.example` to `.env` and replace `your-read-key` with your key. `.env` is git-ignored, so the key stays on your computer. Reading `.env` needs `pip install python-dotenv`; alternatively, export `PURPLEAIR_API_KEY` in the terminal as in Setup. Then run:

```bash
python testing.py
```

It runs every function on real data and prints the results. Each module also has a quick offline check, e.g. `python -m purpleair_lilaq.data`.

## Citation

The PM2.5 correction in `correct_pm25` and `add_corrected_column` comes from:

> Barkjohn, K. K., Gantt, B., & Clements, A. L. (2021). Development and application of a United States-wide correction for PM2.5 data collected with the PurpleAir sensor. *Atmospheric Measurement Techniques*, 14(6), 4617–4637. https://doi.org/10.5194/amt-14-4617-2021

If you use the corrected values in published work, please cite that paper.

## License

MIT. See [LICENSE](LICENSE).