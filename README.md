# Jobsite Weather Planner

Python desktop application built with Tkinter and the standard library.

## Run

Use Python 3.9 or newer with Tkinter installed:

```sh
python3 app.py
```

The app loads forecast data from Open-Meteo and map tiles from OpenStreetMap. An internet connection is needed for fresh forecasts, map tiles, and reverse address lookup. Selected location, date, units, work hours, activities, and the latest successful forecast are saved in `~/.jobsite_weather_planner/settings.json`; map tiles are cached under `~/.cache/jobsite_weather_planner/`.

HTTPS certificate checks remain enabled. The app uses the configured Python CA bundle, `certifi` when installed, or common system CA bundle locations. If none is available, install/update the certificate bundle for your Python distribution; on python.org macOS builds this is provided by that installation's **Install Certificates.command**.

The page has a vertical scrollbar; scroll over the map to zoom around the pointer, drag to pan, and click to choose a site. The map starts near Star, Idaho. Set the planning date and work window, then refresh the forecast. The app rates crane lifts, concrete pours, and roofing with the planning thresholds in [spec.md](spec.md). Use **Save PDF**, **Export CSV**, or **Copy summary** to export the forecast.

Ratings are planning guidance only. Confirm crane limits, concrete procedures, and roofing requirements against project documents and with qualified personnel.
