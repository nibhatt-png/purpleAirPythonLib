"""
purpleair_lilaq.plotting - Charts and maps for PurpleAir data.

Example:
    from purpleair_lilaq import plot_history, map_sensors

    plot_history(history_df, pm25_column="pm2.5_atm")
    map_sensors(sensors_df).save("sensors_map.html")
"""

import matplotlib.pyplot as plt
import folium

from .aqi import PM25_BREAKPOINTS, pm25_to_aqi, aqi_category

# Official EPA colors for each AQI category
AQI_COLORS = {
    "Good": "#00E400",
    "Moderate": "#FFFF00",
    "Unhealthy for Sensitive Groups": "#FF7E00",
    "Unhealthy": "#FF0000",
    "Very Unhealthy": "#8F3F97",
    "Hazardous": "#7E0023",
}


def plot_history(df, pm25_column="pm2.5_atm", title="PM2.5 over time", save_as=None):
    """
    Line chart of PM2.5 over time, with AQI color bands behind it.
    Use clean_history() on the data first so it's sorted by time.
    save_as="plot.png" saves the picture instead of only showing it.
    """
    fig, ax = plt.subplots(figsize=(10, 5))

    # Only draw bands up to a bit above the highest reading
    top = max(df[pm25_column].max() * 1.2, 12)

    # Colored background bands, one per AQI category
    for conc_lo, conc_hi, _, _, category in PM25_BREAKPOINTS:
        if conc_lo > top:
            break
        ax.axhspan(conc_lo, min(conc_hi, top), color=AQI_COLORS[category],
                   alpha=0.25, label=category)

    # The actual data line
    ax.plot(df["time_stamp"], df[pm25_column], color="black", linewidth=1.5)

    ax.set_ylim(0, top)
    ax.set_xlabel("Time")
    ax.set_ylabel("PM2.5 (µg/m³)")
    ax.set_title(title)
    ax.legend(loc="upper left", fontsize=8)
    fig.autofmt_xdate()   # tilt the dates so they don't overlap
    fig.tight_layout()

    if save_as:
        fig.savefig(save_as, dpi=150)
    plt.show()
    return fig


def map_sensors(df, pm25_column="pm2.5", zoom_start=12):
    """
    Map of sensors, each dot colored by its AQI.
    The table needs "latitude", "longitude" and a PM2.5 column
    (what get_sensors + to_dataframe gives you).
    Returns a folium map - in Jupyter it shows itself;
    otherwise do .save("map.html") and open the file.
    """
    center = [df["latitude"].mean(), df["longitude"].mean()]
    # Esri street map tiles: free, no key, and they work when the map is
    # opened as a local file (OpenStreetMap's own servers block that).
    m = folium.Map(location=center, zoom_start=zoom_start, tiles="Esri.WorldStreetMap")

    for _, row in df.iterrows():
        aqi = pm25_to_aqi(row[pm25_column])
        category = aqi_category(aqi)
        color = AQI_COLORS.get(category, "gray")   # gray if no reading
        name = row.get("name", "Sensor")

        folium.CircleMarker(
            location=[row["latitude"], row["longitude"]],
            radius=9,
            color="black",
            weight=1,
            fill=True,
            fill_color=color,
            fill_opacity=0.9,
            popup=f"{name}<br>AQI: {aqi} ({category})",
        ).add_to(m)

    return m


if __name__ == "__main__":
    # Quick check with fake data
    import pandas as pd

    times = pd.date_range("2026-10-01", periods=24, freq="h", tz="America/Los_Angeles")
    pm = [5, 6, 8, 12, 18, 25, 30, 38, 42, 36, 28, 20,
          15, 12, 10, 9, 8, 11, 16, 22, 19, 14, 9, 6]
    history = pd.DataFrame({"time_stamp": times, "pm2.5_atm": pm})
    plot_history(history, save_as="test_plot.png")

    sensors = pd.DataFrame({
        "name": ["Lab", "Park", "Freeway"],
        "latitude": [34.10, 34.12, 34.07],
        "longitude": [-117.71, -117.73, -117.69],
        "pm2.5": [6.0, 22.0, 41.0],
    })
    map_sensors(sensors).save("test_map.html")
    print("Saved test_plot.png and test_map.html")