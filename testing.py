"""
testing.py - Test the whole library with real PurpleAir data.

Before running:
  1. pip install -e .            (from the repo folder)
  2. Give the script your PurpleAir read key, either way works:
       - make a file called .env next to this one containing
             PURPLEAIR_API_KEY=your-read-key
         (.env is git-ignored, so the key never gets pushed), or
       - export PURPLEAIR_API_KEY="your-read-key" in the terminal
  3. Run:  python testing.py
"""

# Load PURPLEAIR_API_KEY from a .env file if python-dotenv is installed.
# Without it, the key must already be set in the terminal.
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from datetime import datetime, timedelta

from purpleair_lilaq import pm25_to_aqi_and_category
from purpleair_lilaq import PurpleAirClient
from purpleair_lilaq import (to_dataframe, clean_history, add_aqi_column,
                  daily_average, check_channels, save_csv)
from purpleair_lilaq import plot_history, map_sensors

# Rough location of Claremont - change to the lab's exact coordinates if you like
LAB_LAT, LAB_LON = 34.10, -117.71


print("\n--- Test 1: AQI math (no internet) ---")
print(pm25_to_aqi_and_category(20), " <- should be (71, 'Moderate')")


print("\n--- Test 2: connect to PurpleAir ---")
pa = PurpleAirClient()   # reads PURPLEAIR_API_KEY
print("Client created")


print("\n--- Test 3: sensors near the lab ---")
raw = pa.sensors_near(LAB_LAT, LAB_LON, radius_km=5)
sensors = to_dataframe(raw)
sensors = add_aqi_column(sensors)
print(f"Found {len(sensors)} sensors")
print(sensors.head())


print("\n--- Test 4: one sensor's current reading ---")
sensor_index = int(sensors["sensor_index"].iloc[0])   # just use the first one found
one = pa.get_sensor(sensor_index, fields=["name", "pm2.5", "humidity"])
print(one)


print("\n--- Test 5: last 2 days of history ---")
end = datetime.now()
start = end - timedelta(days=2)
raw = pa.get_history(sensor_index, start, end,
                     fields=["pm2.5_atm", "pm2.5_atm_a", "pm2.5_atm_b", "humidity"])
history = clean_history(to_dataframe(raw))
history = add_aqi_column(history, pm25_column="pm2.5_atm")
print(history.head())


print("\n--- Test 6: check A/B channels ---")
history = check_channels(history)
bad = (~history["channels_agree"]).sum()
print(f"{bad} of {len(history)} readings flagged as bad")


print("\n--- Test 7: daily averages ---")
print(daily_average(history))


print("\n--- Test 8: save to CSV ---")
save_csv(history, "test_history.csv")


print("\n--- Test 9: map ---")
map_sensors(sensors).save("test_map.html")
print("Saved test_map.html - open it in your browser")


print("\n--- Test 10: plot (a window will pop up) ---")
plot_history(history, title=f"Sensor {sensor_index} - last 2 days")

from purpleair_lilaq import add_corrected_column

print("\n--- Test 11: EPA correction ---")
end = datetime.now()
start = end - timedelta(days=7)
raw = pa.get_history(29229, start, end,
                     fields=["pm2.5_atm", "pm2.5_cf_1_a", "pm2.5_cf_1_b", "humidity"])
df = clean_history(to_dataframe(raw))
df = add_corrected_column(df)
print(df[["time_stamp", "pm2.5_atm", "pm25_corrected", "humidity"]].head(10))
print(daily_average(df, pm25_column="pm25_corrected"))

print("\nAll tests finished!")

