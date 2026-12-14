# US aviation and space weather

These scripts examine US flight delays and ionospheric observations around the May 2024 Gannon storm.

| Script | Inputs and purpose |
| --- | --- |
| `download_cors.py` | Collect station coordinates from the US National Geodetic Survey. |
| `visualize_cors.py` | Map the stations in `cors_coordinates.csv`. |
| `download_rinex.py` | Download GNSS observation files for the stations from May 5 through 15, 2024. |
| `process_cors.py` | Read RINEX observations and estimate changes in total electron content. |
| `main.py` | Summarize US Bureau of Transportation Statistics flight delays using the May 2024 on-time performance CSV and `airports.csv`. |

For the space weather and flight monitoring dashboard, see [aviation-dash](https://github.com/denniesbor/aviation-dash).
