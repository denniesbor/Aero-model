# %%
#!/usr/bin/env python3
# RINEX Data Processor for Ionospheric Disturbances
# All-in-one script for processing RINEX data and detecting ionospheric disturbances

import georinex as gr
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import datetime


# Core calculation functions
def calculate_tec(L1, L2, f1=1575.42e6, f2=1227.60e6):
    """Calculate TEC from phase measurements"""
    K = 40.3082e16  # Ionospheric constant
    factor = (f1**2 * f2**2) / (K * (f1**2 - f2**2))
    lambda1, lambda2 = 299792458 / f1, 299792458 / f2

    # Calculate TEC
    tec = factor * (L1 * lambda1 - L2 * lambda2)

    # Remove jumps/discontinuities
    tec_diff = np.diff(tec)
    jump_indices = np.where(np.abs(tec_diff) > 5)[0]  # 5 TECU threshold

    for idx in jump_indices:
        tec[idx + 1 :] -= tec_diff[idx]

    return tec


def calculate_rot(tec, time_values):
    """Calculate Rate of TEC (ROT) in TECU/min"""
    rot = np.zeros_like(tec) * np.nan

    for i in range(1, len(tec)):
        if ~np.isnan(tec[i]) and ~np.isnan(tec[i - 1]):
            dt = (time_values[i] - time_values[i - 1]) / np.timedelta64(1, "m")
            if dt > 0:
                rot[i] = (tec[i] - tec[i - 1]) / dt

    return rot


def calculate_roti(rot, window=10):
    """Calculate ROTI (standard deviation of ROT in a sliding window)"""
    roti = np.zeros_like(rot) * np.nan

    for i in range(window, len(rot)):
        window_data = rot[i - window : i]
        valid_window = ~np.isnan(window_data)
        if np.sum(valid_window) >= window / 2:
            roti[i] = np.std(window_data[valid_window])

    return roti


def calculate_multipath(L1, L2, P1, P2):
    """Calculate multipath using Code-Minus-Carrier (CMC) method"""
    # Constants
    f1, f2 = 1575.42e6, 1227.60e6  # GPS L1/L2 frequencies (Hz)
    lambda1, lambda2 = 299792458 / f1, 299792458 / f2  # Wavelengths

    # Convert carrier phase from cycles to meters
    phi1 = L1 * lambda1
    phi2 = L2 * lambda2

    # Calculate multipath using CMC method
    MP1 = P1 - phi1 - (2 * f1**2 / (f1**2 - f2**2)) * (phi1 - phi2)
    MP2 = P2 - phi2 - (2 * f2**2 / (f1**2 - f2**2)) * (phi2 - phi1)

    return MP1, MP2


# RINEX processing functions
def extract_observation_data(rinex_data, sv):
    """Extract observation data for a satellite"""
    # Get carrier phase data
    L1 = rinex_data["L1"].sel(sv=sv).values
    L2 = rinex_data["L2"].sel(sv=sv).values

    # Get pseudorange data (handling different naming conventions)
    try:
        P1 = rinex_data["P1"].sel(sv=sv).values
    except:
        P1 = (
            rinex_data["C1"].sel(sv=sv).values
            if "C1" in rinex_data
            else np.full_like(L1, np.nan)
        )

    try:
        P2 = rinex_data["P2"].sel(sv=sv).values
    except:
        P2 = (
            rinex_data["C2"].sel(sv=sv).values
            if "C2" in rinex_data
            else np.full_like(L2, np.nan)
        )

    return L1, L2, P1, P2


def process_satellite(rinex_data, sv):
    """Process GNSS data for a single satellite"""
    # Skip if no dual-frequency data
    if (
        np.isnan(rinex_data["L1"].sel(sv=sv)).all()
        or np.isnan(rinex_data["L2"].sel(sv=sv)).all()
    ):
        return None

    # Extract observation data
    L1, L2, P1, P2 = extract_observation_data(rinex_data, sv)

    # Calculate metrics
    tec = calculate_tec(L1, L2)
    rot = calculate_rot(tec, rinex_data.time.values)
    roti = calculate_roti(rot)
    mp1, mp2 = calculate_multipath(L1, L2, P1, P2)

    return {"tec": tec, "rot": rot, "roti": roti, "mp1": mp1, "mp2": mp2}


def process_rinex_file(file_path):
    """Process a single RINEX file"""
    try:
        data = gr.load(file_path)
        site_id = file_path.name[:4]  # Extract site ID from filename
        day = file_path.stem.split(site_id)[1][:3]  # Extract day number

        metrics = {
            "site_id": site_id,
            "day": day,
            "time": data.time,
            "tec": {},
            "roti": {},
            "mp1": {},
            "mp2": {},
        }

        # Process each satellite
        for sv in data["sv"].values:
            result = process_satellite(data, sv)
            if result:
                metrics["tec"][sv] = result["tec"]
                metrics["roti"][sv] = result["roti"]
                metrics["mp1"][sv] = result["mp1"]
                metrics["mp2"][sv] = result["mp2"]

        return metrics

    except Exception as e:
        print(f"Error processing {file_path.name}: {str(e)}")
        return None


def process_site(site_path, days_range="13[0-3]"):
    """Process all RINEX files for a site"""
    site_id = site_path.name
    print(f"Processing site: {site_id}")

    # Find RINEX files for specific days
    pattern = f"{site_id}{days_range}0.24d.gz"
    files = sorted(site_path.glob(pattern))

    if not files:
        print(f"No matching files found for {site_id} with pattern {pattern}")
        return None

    # Process each file
    all_metrics = {}
    for file in files:
        print(f"  Loading {file.name}")
        metrics = process_rinex_file(file)
        if metrics:
            all_metrics[metrics["day"]] = metrics
            print(f"  Processed day {metrics['day']}")

    return all_metrics


# Analysis functions
def identify_disturbances(metrics, threshold=0.3):
    """Identify periods of ionospheric disturbances based on ROTI"""
    disturbances = []

    for day, day_metrics in metrics.items():
        time = day_metrics["time"]

        for sv in day_metrics["roti"]:
            roti = day_metrics["roti"][sv]

            # Find periods where ROTI exceeds threshold
            high_roti_indices = np.where(roti > threshold)[0]

            if len(high_roti_indices) > 0:
                # Group consecutive indices
                groups = np.split(
                    high_roti_indices, np.where(np.diff(high_roti_indices) > 1)[0] + 1
                )

                for group in groups:
                    if len(group) >= 3:  # At least 3 consecutive high ROTI points
                        start_time = time[group[0]]
                        end_time = time[group[-1]]
                        max_roti = np.max(roti[group])

                        # Calculate duration in minutes (as plain float)
                        try:
                            duration = float(
                                (end_time - start_time) / np.timedelta64(1, "m")
                            )
                        except:
                            # If there's an issue with conversion, just store the value as is
                            duration = (end_time - start_time) / np.timedelta64(1, "m")

                        disturbances.append(
                            {
                                "day": day,
                                "satellite": sv,
                                "start_time": start_time,
                                "end_time": end_time,
                                "duration_minutes": duration,
                                "max_roti": max_roti,
                            }
                        )

    return pd.DataFrame(disturbances)


def summarize_disturbances(disturbances_df):
    """Generate summary statistics for detected disturbances"""
    if disturbances_df.empty:
        return "No significant disturbances detected"

    # Convert xarray DataArray to plain float values for better display
    if "duration_minutes" in disturbances_df.columns:
        try:
            # Check if value is an xarray DataArray
            sample = disturbances_df["duration_minutes"].iloc[0]
            if hasattr(sample, "values"):
                disturbances_df["duration_minutes"] = disturbances_df[
                    "duration_minutes"
                ].apply(lambda x: float(x.values) if hasattr(x, "values") else x)
        except:
            pass

    summary = {
        "total_events": len(disturbances_df),
        "mean_duration": disturbances_df["duration_minutes"].mean(),
        "max_roti": disturbances_df["max_roti"].max(),
        "satellites_affected": disturbances_df["satellite"].nunique(),
        "top_events": disturbances_df.sort_values("max_roti", ascending=False).head(5),
    }

    return summary


# Visualization functions
def plot_roti_timeseries(metrics, satellites=None, threshold=0.3):
    """Plot ROTI time series for selected satellites"""
    plt.figure(figsize=(12, 8))

    # Process each satellite separately
    for day, day_metrics in metrics.items():
        time = day_metrics["time"].values  # Convert to numpy array

        for sv in day_metrics["roti"]:
            if satellites and sv not in satellites:
                continue

            roti = day_metrics["roti"][sv]

            # Filter out NaN values for plotting
            valid_indices = ~np.isnan(roti)
            if np.sum(valid_indices) > 0:
                plt.plot(
                    time[valid_indices],
                    roti[valid_indices],
                    label=f"SV {sv} (Day {day})",
                )

    # Add threshold line
    plt.axhline(
        y=threshold, color="r", linestyle="--", label=f"Threshold ({threshold})"
    )

    plt.title("ROTI Time Series")
    plt.xlabel("Time")
    plt.ylabel("ROTI (TECU/min)")
    plt.legend(loc="upper left", bbox_to_anchor=(1, 1))
    plt.grid(True)
    plt.tight_layout()

    return plt


def plot_satellite_metrics_concatenated(metrics, satellite):
    """Plot multiple metrics for a single satellite with all days concatenated into a single timeline

    Args:
        metrics: Dictionary of calculated metrics
        satellite: Satellite ID to plot
    """
    # Check if satellite exists in any day
    days_with_data = []
    for day, day_metrics in metrics.items():
        if satellite in day_metrics["tec"]:
            days_with_data.append(day)

    if not days_with_data:
        print(f"No data available for satellite {satellite} on any day")
        return None

    # Create a figure with multiple subplots
    fig, axs = plt.subplots(4, 1, figsize=(14, 16), sharex=True)

    # Initialize lists to store data points and indices
    tec_x, tec_y = [], []
    roti_x, roti_y = [], []
    mp1_x, mp1_y = [], []
    mp2_x, mp2_y = [], []
    day_boundaries = []
    point_count = 0

    # Convert day numbers to dates (assuming days are in format '130', '131', etc. for 2024)
    day_to_date = {
        "130": "05/09",  # Day 130 is May 9th
        "131": "05/10",  # Day 131 is May 10th
        "132": "05/11",  # Day 132 is May 11th
        "133": "05/12",  # Day 133 is May 12th
        "134": "05/13",  # Day 134 is May 13th
    }

    # Process each day and build separate arrays for each metric
    for i, day in enumerate(sorted(days_with_data)):
        day_metrics = metrics[day]
        if satellite not in day_metrics["tec"]:
            continue

        # Mark day boundary
        if i > 0:
            day_boundaries.append(point_count)

        # Process TEC
        tec = day_metrics["tec"][satellite]
        valid_indices = ~np.isnan(tec)
        if np.sum(valid_indices) > 0:
            indices = np.where(valid_indices)[0]
            tec_x.extend(range(point_count, point_count + len(indices)))
            tec_y.extend(tec[valid_indices])
            point_count += len(indices)

        # Process ROTI
        roti = day_metrics["roti"][satellite]
        valid_indices = ~np.isnan(roti)
        if np.sum(valid_indices) > 0:
            indices = np.where(valid_indices)[0]
            roti_x.extend(range(len(roti_x), len(roti_x) + len(indices)))
            roti_y.extend(roti[valid_indices])

        # Process MP1
        mp1 = day_metrics["mp1"][satellite]
        valid_indices = ~np.isnan(mp1)
        if np.sum(valid_indices) > 0:
            indices = np.where(valid_indices)[0]
            mp1_x.extend(range(len(mp1_x), len(mp1_x) + len(indices)))
            mp1_y.extend(mp1[valid_indices])

        # Process MP2
        mp2 = day_metrics["mp2"][satellite]
        valid_indices = ~np.isnan(mp2)
        if np.sum(valid_indices) > 0:
            indices = np.where(valid_indices)[0]
            mp2_x.extend(range(len(mp2_x), len(mp2_x) + len(indices)))
            mp2_y.extend(mp2[valid_indices])

    # Plot data
    if tec_x:
        axs[0].plot(tec_x, tec_y)
    if roti_x:
        axs[1].plot(roti_x, roti_y)
    if mp1_x:
        axs[2].plot(mp1_x, mp1_y)
    if mp2_x:
        axs[3].plot(mp2_x, mp2_y)

    # Add day boundary lines
    for i, boundary in enumerate(day_boundaries):
        for ax in axs:
            ax.axvline(x=boundary, color="r", linestyle="--")
            date_label = day_to_date.get(
                days_with_data[i + 1], f"Day {days_with_data[i+1]}"
            )
            ax.text(
                boundary,
                ax.get_ylim()[1] * 0.9,
                date_label,
                rotation=90,
                verticalalignment="top",
            )

    # Add first day label
    if days_with_data:
        date_label = day_to_date.get(days_with_data[0], f"Day {days_with_data[0]}")
        axs[0].text(
            0,
            axs[0].get_ylim()[1] * 0.9,
            date_label,
            rotation=90,
            verticalalignment="top",
        )

    # Set titles and labels
    axs[0].set_title(f"Metrics for SV {satellite} (Concatenated Timeline)")
    axs[0].set_ylabel("TEC (TECU)")
    axs[0].grid(True)

    axs[1].set_ylabel("ROTI (TECU/min)")
    axs[1].axhline(y=0.3, color="g", linestyle="--", label="Threshold (0.3)")
    axs[1].grid(True)
    axs[1].legend()

    axs[2].set_ylabel("MP1 (m)")
    axs[2].grid(True)

    axs[3].set_ylabel("MP2 (m)")
    axs[3].set_xlabel("Time Points (concatenated)")
    axs[3].grid(True)

    plt.tight_layout()
    return fig


# Main function
def main():
    data_path = Path("gannon_storm_rinex")

    # Process sites
    sites = [
        "1lsu",
        "eurk",
        "fair",
        "reso",
        "pboc",
        "dunn",
    ]  # Northern stations with good ionospheric monitoring

    # Read the site coords
    site_coords = pd.read_csv("cors_coordinates.csv")

    try:
        # Attempt to loop over the sites

        for site in sites:
            site_path = data_path / site
            site = site_coords[site_coords.station_id == site.upper()]
            site_lat = site.latitude.values[0]
            site_lon = site.longitude.values[0]

            site_metrics = process_site(site_path)

            print(f"\nProcessing site {site} at lat: {site_lat}, lon: {site_lon}")

            if site_metrics:
                # Identify disturbances
                disturbances = identify_disturbances(site_metrics)

                # Summarize results
                summary = summarize_disturbances(disturbances)
                print(f"\nSummary for site {site}:")
                print(summary)

                # Save to CSV
                disturbances.to_csv(f"{site}_disturbances.csv", index=False)
                print(f"Saved disturbances to {site}_disturbances.csv")

                # Generate plots
                if not disturbances.empty:
                    # Get top affected satellites
                    top_sats = (
                        disturbances["satellite"].value_counts().head(5).index.tolist()
                    )

                    # Plot ROTI for top satellites
                    plt_roti = plot_roti_timeseries(site_metrics, satellites=top_sats)
                    plt_roti.savefig(f"{site}_roti_timeseries.png")
                    print(f"Saved ROTI time series plot to {site}_roti_timeseries.png")

                    # Plot detailed metrics for the top satellites with concatenated timeline
                    for i, satellite in enumerate(
                        top_sats[:3]
                    ):  # Process top 3 satellites
                        # Generate concatenated plot
                        concat_fig = plot_satellite_metrics_concatenated(
                            site_metrics, satellite
                        )
                        if concat_fig:
                            concat_fig.savefig(
                                f"figures/{site}_satellite_{satellite}_concatenated_metrics.png"
                            )
                            print(
                                f"Saved concatenated metrics plot for satellite {satellite}"
                            )
                            plt.close(concat_fig)  # Close to free memory

    except Exception as e:
        print(f"Error processing site {site}: {str(e)}")
        continue

    finally:
        print("Processing completed for all sites.")


if __name__ == "__main__":
    main()
