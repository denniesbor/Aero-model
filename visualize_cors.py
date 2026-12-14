import os
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import cartopy.crs as ccrs
import cartopy.feature as cfeature

# Load the coordinate dataframe
cors_df = pd.read_csv("cors_coordinates.csv")

# Create figure and axes
fig = plt.figure(figsize=(16, 8))
ax = plt.axes(projection=ccrs.Robinson())


def setup_map(ax, spatial_extent=[-180, 180, -90, 90]):
    ax.set_extent(spatial_extent, ccrs.PlateCarree())

    ax.add_feature(cfeature.LAND, facecolor="#F0F0F0")
    ax.add_feature(cfeature.COASTLINE, linewidth=0.5, edgecolor="grey")
    ax.add_feature(cfeature.LAKES, alpha=0.5, linewidth=0.5, edgecolor="grey")

    gl = ax.gridlines(
        draw_labels=False, linewidth=0.2, color="grey", alpha=0.5, linestyle="--"
    )

    return ax


# Set up the map
setup_map(ax)

# Plot all CORS stations
ax.scatter(
    cors_df["longitude"],
    cors_df["latitude"],
    transform=ccrs.PlateCarree(),
    s=10,  # marker size
    alpha=0.7,
    c="blue",
    edgecolor="none",
    zorder=5,
)

# Add title
plt.title(f"Global Distribution of CORS Stations (n={len(cors_df)})", fontsize=14)

plt.tight_layout()
plt.savefig("cors_global_distribution.png", dpi=300)
plt.show()
