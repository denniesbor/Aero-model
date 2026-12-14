# %%
import pandas as pd
import matplotlib.pyplot as plt
from typing import Optional, List, Dict
import requests
from datetime import datetime
import os
from dotenv import load_dotenv
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# %%
df = pd.read_csv(
    "On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2024_5.csv"
)


# %%
# Filter for May 2024
may_df = df[df["Month"] == 5]


def plot_may_delays(df):
    """Plot different types of delays for May 2024"""

    plt.figure(figsize=(12, 6))

    delay_types = [
        "CarrierDelay",
        "WeatherDelay",
        "NASDelay",
        "SecurityDelay",
        "LateAircraftDelay",
    ]

    # Group by DayofMonth for May
    daily_delays = df.groupby("DayofMonth")[delay_types].mean()

    # Create the line plot
    for delay_type in delay_types:
        plt.plot(
            daily_delays.index,
            daily_delays[delay_type],
            label=delay_type.replace("Delay", ""),
            linewidth=2,
            marker="o",
        )

    plt.title("Average Flight Delays by Type - May 2024", pad=20)
    plt.xlabel("Day of Month")
    plt.ylabel("Average Delay (minutes)")
    plt.legend(bbox_to_anchor=(1.05, 1), loc="upper left")
    plt.grid(True, linestyle="--", alpha=0.7)

    # Set x-axis to show all days
    plt.xticks(range(1, 32))

    plt.tight_layout()
    return plt


# Create the plot
plot_may_delays(may_df)
plt.show()

# Show summary statistics for May
print("\nMay 2024 Delay Statistics (in minutes):")
delay_types = [
    "CarrierDelay",
    "WeatherDelay",
    "NASDelay",
    "SecurityDelay",
    "LateAircraftDelay",
]
print(may_df[delay_types].agg(["mean", "max", "std"]).round(2))

# %%
# Get unique airports and their locations
# Get unique combinations of Origin airports and their locations
airports_df = (
    df[["Origin", "OriginCityName", "OriginState"]]
    .drop_duplicates()
    .rename(
        columns={"Origin": "Airport", "OriginCityName": "City", "OriginState": "State"}
    )
    .dropna()
)

print("\nNumber of unique airports:", len(airports_df))
print("\nSample of airports and their locations:")
print(airports_df.head())

# Sort alphabetically by airport code
airports_df = airports_df.sort_values("Airport")

print("\nNumber of unique airports:", len(airports_df))
print("\nSample of airports and their locations:")
print(airports_df.head())


# Let's analyze delays by airport
def analyze_airport_delays(df):
    """Analyze average delays for each airport"""
    delay_types = [
        "CarrierDelay",
        "WeatherDelay",
        "NASDelay",
        "SecurityDelay",
        "LateAircraftDelay",
    ]

    airport_delays = df.groupby("Origin")[delay_types].mean().round(2)
    airport_delays["TotalDelay"] = airport_delays.sum(axis=1)

    # Sort by total delay
    return airport_delays.sort_values("TotalDelay", ascending=False)


# Show top 10 airports with highest delays
top_delays = analyze_airport_delays(may_df)
print("\nTop 10 airports with highest average delays in May 2024:")
print(top_delays.head(10))

# %%
# Read the airports locs
airports_locs = pd.read_csv("airports.csv") # Source bts.gov
# %%
airport_columns = [
    "Loc_Id",  # Airport identifier
    "City",
    "State_Name",
    "Ref_Point_",  # Latitude
    "Ref_Poin_1",  # Longitude
    "Elevation",
    "Mag_Var",  # Magnetic variation (relevant for space weather effects)
    "Position_S",  # Geographic position
]

# %%
airports_locs[airport_columns].head()
# %%
airports_locs.Loc_Id.unique()

# %%
# Let's examine the patterns in the delay data airport codes
delay_airports = may_df["Origin"].unique()

# Categorize codes by prefix to understand what types we have
airport_prefixes = {}
for code in delay_airports:
    prefix = code[:2]  # First two letters
    if prefix not in airport_prefixes:
        airport_prefixes[prefix] = []
    airport_prefixes[prefix].append(code)

print("Airport code patterns:")
for prefix, airports in airport_prefixes.items():
    print(f"\nPrefix {prefix}: {len(airports)} airports")
    print("Sample:", sorted(airports)[:5])

# %%
