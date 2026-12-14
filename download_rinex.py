import os
import time
import requests
import pandas as pd
from datetime import datetime, timedelta
import concurrent.futures


def download_rinex_file(station_id, year, doy, output_dir="rinex_data"):
    """
    Download a RINEX file for a specific station and date

    Args:
        station_id: 4-character CORS station ID
        year: 4-digit year
        doy: Day of year (1-366)
        output_dir: Directory to save files

    Returns:
        Boolean: True if successful, False otherwise
    """
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Format year and day of year
    yy = str(year)[-2:]  # Last two digits of year
    doy_str = f"{doy:03d}"  # Zero-padded day of year
    station_id = station_id.lower()  # CORS IDs are lowercase in URLs

    # File extensions to try (o=observation, d=Hatanaka compressed)
    extensions = ["d.gz", "o.gz"]

    # Output file path - will be set when a download succeeds
    output_file = None

    # Try AWS S3 bucket first
    for ext in extensions:
        url = f"https://noaa-cors-pds.s3.amazonaws.com/rinex/{year}/{doy_str}/{station_id}/{station_id}{doy_str}0.{yy}{ext}"
        try:
            response = requests.get(url, timeout=15)
            if response.status_code == 200:
                output_file = os.path.join(
                    output_dir, f"{station_id}{doy_str}0.{yy}{ext}"
                )
                with open(output_file, "wb") as f:
                    f.write(response.content)
                return True
        except Exception:
            pass

    # If AWS failed, try NGS servers
    for ext in extensions:
        url = f"https://geodesy.noaa.gov/corsdata/rinex/{year}/{doy_str}/{station_id}/{station_id}{doy_str}0.{yy}{ext}"
        try:
            response = requests.get(url, timeout=15)
            if response.status_code == 200:
                output_file = os.path.join(
                    output_dir, f"{station_id}{doy_str}0.{yy}{ext}"
                )
                with open(output_file, "wb") as f:
                    f.write(response.content)
                return True
        except Exception:
            pass

    # If we got here, all downloads failed
    return False


def download_station_for_period(
    station_id, start_date, end_date, output_dir="rinex_data"
):
    """
    Download RINEX files for a station over a date range

    Args:
        station_id: 4-character CORS station ID
        start_date: Start date (datetime)
        end_date: End date (datetime)
        output_dir: Directory to save files

    Returns:
        Dict with download statistics
    """
    success_count = 0
    fail_count = 0

    # Create station directory
    station_dir = os.path.join(output_dir, station_id.lower())
    os.makedirs(station_dir, exist_ok=True)

    # For each day in the range
    current_date = start_date
    while current_date <= end_date:
        year = current_date.year
        doy = current_date.timetuple().tm_yday

        # Try to download
        success = download_rinex_file(station_id, year, doy, station_dir)
        if success:
            success_count += 1
        else:
            fail_count += 1

        # Rate limiting
        time.sleep(1.5)

        # Next day
        current_date += timedelta(days=1)

    return {
        "station_id": station_id,
        "successful": success_count,
        "failed": fail_count,
        "total": success_count + fail_count,
    }


def download_all_stations_gannon_storm(
    cors_df,
    start_date="2024-05-05",
    end_date="2024-05-15",
    output_dir="gannon_storm_rinex",
    max_workers=5,
):
    """
    Download RINEX files for all stations for the Gannon storm period

    Args:
        cors_df: DataFrame with station information
        start_date: Start date (string YYYY-MM-DD)
        end_date: End date (string YYYY-MM-DD)
        output_dir: Directory to save files
        max_workers: Maximum number of concurrent downloads

    Returns:
        DataFrame with download statistics
    """
    # Convert string dates to datetime
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Get station IDs from the DataFrame
    if "ID" in cors_df.columns:
        station_ids = cors_df["ID"].tolist()
    elif "station_id" in cors_df.columns:
        station_ids = cors_df["station_id"].tolist()
    else:
        raise ValueError("No column named 'ID' or 'station_id' found in DataFrame")

    print(
        f"Starting downloads for {len(station_ids)} stations from {start_date} to {end_date}"
    )
    print(f"Using {max_workers} concurrent workers with rate limiting")

    results = []
    completed = 0

    # Use ThreadPoolExecutor for concurrent downloads
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit download tasks
        future_to_station = {
            executor.submit(
                download_station_for_period, station_id, start, end, output_dir
            ): station_id
            for station_id in station_ids
        }

        # Process results as they complete
        for future in concurrent.futures.as_completed(future_to_station):
            station_id = future_to_station[future]
            try:
                result = future.result()
                results.append(result)

                # Update progress
                completed += 1
                success_rate = (
                    result["successful"] / result["total"] * 100
                    if result["total"] > 0
                    else 0
                )
                print(
                    f"[{completed}/{len(station_ids)}] {station_id}: "
                    f"Success: {result['successful']}/{result['total']} ({success_rate:.1f}%)"
                )

            except Exception as e:
                print(
                    f"[{completed}/{len(station_ids)}] Error processing {station_id}: {str(e)}"
                )
                results.append(
                    {
                        "station_id": station_id,
                        "successful": 0,
                        "failed": 0,
                        "total": 0,
                        "error": str(e),
                    }
                )

    # Convert results to DataFrame
    results_df = pd.DataFrame(results)

    # Calculate total statistics
    total_success = sum(results_df["successful"])
    total_fail = sum(results_df["failed"])
    total_files = sum(results_df["total"])
    overall_success_rate = total_success / total_files * 100 if total_files > 0 else 0

    # Save results to CSV
    results_df.to_csv(os.path.join(output_dir, "download_results.csv"), index=False)

    # Print summary
    print("\nDownload Summary:")
    print(f"Total files: {total_files}")
    print(f"Successfully downloaded: {total_success} ({overall_success_rate:.1f}%)")
    print(f"Failed: {total_fail}")
    print(f"Results saved to {os.path.join(output_dir, 'download_results.csv')}")

    return results_df


if __name__ == "__main__":
    # Load CORS coordinates
    cors_df = pd.read_csv("cors_coordinates.csv")

    # Start downloads for Gannon storm period
    download_all_stations_gannon_storm(
        cors_df,
        start_date="2024-05-05",
        end_date="2024-05-15",
        output_dir="gannon_storm_rinex",
        max_workers=5,
    )
