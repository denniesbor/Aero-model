# %%
import os
import requests
import re
import pandas as pd
from bs4 import BeautifulSoup


# Get list of all available station IDs by scraping the directory listing
def get_all_station_ids():
    url = "https://geodesy.noaa.gov/corsdata/coord/coord_14/"
    response = requests.get(url)
    soup = BeautifulSoup(response.text, "html.parser")
    station_ids = []

    for link in soup.find_all("a"):
        href = link.get("href")
        if href and href.endswith("_14.coord.txt"):
            station_id = href.split("_14.coord.txt")[0]
            station_ids.append(station_id)

    return station_ids


# Download a station coordinate file
def download_station_coord(station_id):
    filename = f"{station_id}_14.coord.txt"
    if os.path.exists(f"cors/{filename}"):
        print(f"File {filename} already exists, skipping download.")
        return True

    print(f"Downloading {filename}...")
    os.makedirs("cors", exist_ok=True)
    url = f"https://geodesy.noaa.gov/corsdata/coord/coord_14/{station_id}_14.coord.txt"
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            with open(f"cors/{station_id}_14.coord.txt", "wb") as f:
                f.write(response.content)
            return True
        return False
    except Exception as e:
        print(f"Error downloading {station_id}: {e}")
        return False


# Extract coordinates from a file
def extract_coordinates(file_path):
    try:
        with open(file_path, "r") as f:
            content = f.read()

        # Get station info
        station_match = re.search(r"\((.*?)\),\s+(.*)", content)
        station_id = station_match.group(1) if station_match else "Unknown"

        # Get ITRF2014 position
        pos_match = re.search(
            r"latitude\s+=\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([NS]).*?longitude\s+=\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([EW]).*?ellipsoid height\s+=\s+([-\d.]+)",
            content,
            re.DOTALL,
        )

        if pos_match:
            # Convert DMS to decimal degrees for latitude
            lat_deg = int(pos_match.group(1))
            lat_min = int(pos_match.group(2))
            lat_sec = float(pos_match.group(3))
            lat_dir = pos_match.group(4)

            lat = lat_deg + lat_min / 60 + lat_sec / 3600
            if lat_dir == "S":
                lat = -lat

            # Convert DMS to decimal degrees for longitude
            lon_deg = int(pos_match.group(5))
            lon_min = int(pos_match.group(6))
            lon_sec = float(pos_match.group(7))
            lon_dir = pos_match.group(8)

            lon = lon_deg + lon_min / 60 + lon_sec / 3600
            if lon_dir == "W":
                lon = -lon

            height = float(pos_match.group(9))

            return {
                "station_id": station_id,
                "latitude": lat,
                "longitude": lon,
                "height": height,
            }

        return None
    except Exception as e:
        print(f"Error parsing {file_path}: {e}")
        return None


# Define regions
def assign_region(row):
    lon, lat = row["longitude"], row["latitude"]

    # North America
    if -170 <= lon <= -50 and 15 <= lat <= 85:
        return "North America"

    # Europe
    elif -15 <= lon <= 40 and 35 <= lat <= 75:
        return "Europe"

    # Asia
    elif 40 <= lon <= 150 and 0 <= lat <= 75:
        return "Asia"

    # Pacific
    elif 150 <= lon <= 180 or -180 <= lon <= -170:
        return "Pacific"

    # South America
    elif -85 <= lon <= -35 and -60 <= lat <= 15:
        return "South America"

    # Other
    else:
        return "Other"


# Main function
def main():

    # Get all station IDs
    print("Getting list of station IDs...")
    station_ids = get_all_station_ids()
    print(f"Found {len(station_ids)} stations")

    # Download all coordinate files
    print("Downloading coordinate files...")
    download_count = 0
    for station_id in station_ids:
        if download_station_coord(station_id):
            download_count += 1
            if download_count % 50 == 0:
                print(f"Downloaded {download_count}/{len(station_ids)} files")

    print(f"Downloaded {download_count} coordinate files")

    # Process all files and build a database
    print("Processing coordinate files and building database...")
    results = []

    for filename in os.listdir("cors"):
        if filename.endswith("_14.coord.txt"):
            coord_data = extract_coordinates(os.path.join("cors", filename))
            if coord_data:
                results.append(coord_data)

    # Create a DataFrame and save to CSV
    df = pd.DataFrame(results)
    df["region"] = df.apply(assign_region, axis=1)
    df.to_csv("cors_coordinates.csv", index=False)
    print(f"Saved coordinates for {len(df)} stations to cors_coordinates.csv")


if __name__ == "__main__":
    main()

# %%
