#!/usr/bin/env python3
"""Jobsite Weather Planner: a small, standard-library Tkinter desktop app."""

from __future__ import annotations

import csv
import json
import math
import os
import ssl
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from tkinter import BOTH, END, LEFT, RIGHT, VERTICAL, W, X, Y, BooleanVar, StringVar, Tk, Toplevel, Canvas, filedialog, messagebox, ttk
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


APP_NAME = "Jobsite Weather Planner"
MIN_LAT, MAX_LAT = 24.0, 50.0
MIN_LON, MAX_LON = -125.0, -66.0
DEFAULT_SITE = (43.6900, -116.5000)
BASE_URL = "https://api.open-meteo.com/v1/forecast"
_TLS_CONTEXT = None
COLORS = {
    "ink": "#172b3b", "muted": "#647584", "canvas": "#f4f6f7", "paper": "#ffffff",
    "line": "#dce4e8", "navy": "#18374a", "teal": "#167c79",
    "Go": ("#28714d", "#e7f4ec", "✓"), "Caution": ("#8a5a08", "#fff3d8", "!"),
    "No-Go": ("#a43d3c", "#fbe9e8", "×"), "Data unavailable": ("#5d6570", "#eef0f2", "?"),
}
ACTIVITIES = ("Crane lifts", "Concrete pours", "Roofing")
ACTIVITY_KEYS = {"Crane lifts": "crane", "Concrete pours": "concrete", "Roofing": "roofing"}
ACTIVITY_ICONS = {"Crane lifts": "🏗️", "Concrete pours": "🧱", "Roofing": "🏠"}
STATE_ABBREV = {
    "Alabama":"AL", "Arizona":"AZ", "Arkansas":"AR", "California":"CA", "Colorado":"CO", "Connecticut":"CT", "Delaware":"DE", "Florida":"FL", "Georgia":"GA", "Idaho":"ID", "Illinois":"IL", "Indiana":"IN", "Iowa":"IA", "Kansas":"KS", "Kentucky":"KY", "Louisiana":"LA", "Maine":"ME", "Maryland":"MD", "Massachusetts":"MA", "Michigan":"MI", "Minnesota":"MN", "Mississippi":"MS", "Missouri":"MO", "Montana":"MT", "Nebraska":"NE", "Nevada":"NV", "New Hampshire":"NH", "New Jersey":"NJ", "New Mexico":"NM", "New York":"NY", "North Carolina":"NC", "North Dakota":"ND", "Ohio":"OH", "Oklahoma":"OK", "Oregon":"OR", "Pennsylvania":"PA", "Rhode Island":"RI", "South Carolina":"SC", "South Dakota":"SD", "Tennessee":"TN", "Texas":"TX", "Utah":"UT", "Vermont":"VT", "Virginia":"VA", "Washington":"WA", "West Virginia":"WV", "Wisconsin":"WI", "Wyoming":"WY", "District of Columbia":"DC"
}


def settings_path() -> Path:
    return Path.home() / ".jobsite_weather_planner" / "settings.json"


def safe_float(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def parse_time(value: str) -> datetime_time:
    return datetime.strptime(value.strip(), "%H:%M").time()


def request_json(url: str, timeout: int = 18):
    req = urllib.request.Request(url, headers={"User-Agent": "JobsiteWeatherPlanner/1.0 (desktop planning tool)"})
    with urllib.request.urlopen(req, timeout=timeout, context=tls_context()) as response:
        return json.loads(response.read().decode("utf-8"))


def tls_context():
    """Use normal TLS verification, with common system CA bundles as fallbacks."""
    global _TLS_CONTEXT
    if _TLS_CONTEXT is not None:
        return _TLS_CONTEXT
    paths = ssl.get_default_verify_paths()
    candidates = [os.environ.get("SSL_CERT_FILE"), paths.cafile]
    try:
        import certifi
        candidates.append(certifi.where())
    except ImportError:
        pass
    candidates.extend(("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/usr/local/etc/openssl/cert.pem"))
    capaths = [os.environ.get("SSL_CERT_DIR"), paths.capath, "/etc/ssl/certs"]
    for cafile in candidates:
        if not cafile or not os.path.isfile(cafile):
            continue
        try:
            capath = next((path for path in capaths if path and os.path.isdir(path)), None)
            _TLS_CONTEXT = ssl.create_default_context(cafile=cafile, capath=capath)
            return _TLS_CONTEXT
        except (OSError, ssl.SSLError):
            continue
    # This also honors OpenSSL's compiled-in store and SSL_CERT_DIR if present.
    context = ssl.create_default_context()
    if context.cert_store_stats().get("x509_ca", 0) == 0:
        raise ssl.SSLError("No trusted CA certificates found. Install Python's certificate bundle or configure SSL_CERT_FILE.")
    _TLS_CONTEXT = context
    return _TLS_CONTEXT


def validate_value(key: str, value):
    number = safe_float(value)
    if number is None:
        return None
    limits = {
        "temperature_2m": (-150, 150), "apparent_temperature": (-150, 150),
        "temperature_2m_max": (-150, 150), "temperature_2m_min": (-150, 150),
        "precipitation_probability": (0, 100), "precipitation": (0, 100),
        "precipitation_sum": (0, 100), "precipitation_probability_max": (0, 100),
        "wind_speed_10m": (0, 300), "wind_gusts_10m": (0, 350),
        "relative_humidity_2m": (0, 100),
    }
    low, high = limits.get(key, (-math.inf, math.inf))
    return number if low <= number <= high else None


def hourly_value(hourly, key, index):
    values = hourly.get(key) or []
    return validate_value(key, values[index]) if index < len(values) else None


def rate_crane(wind, gust):
    if wind is None or gust is None:
        return "Data unavailable", "Sustained wind or gust data is missing."
    if wind > 25 or gust > 30:
        return "No-Go", f"Wind reached {wind:.1f} mph sustained / {gust:.1f} mph gust (No-Go above 25 / 30 mph)."
    if wind > 20 or gust > 25:
        return "Caution", f"Wind reached {wind:.1f} mph sustained / {gust:.1f} mph gust (Caution above 20 / 25 mph)."
    return "Go", f"Wind stayed at or below 20 mph sustained and 25 mph gust."


def rate_concrete(temp):
    if temp is None:
        return "Data unavailable", "Temperature data is missing."
    if temp < 40:
        return "No-Go", f"Temperature reached {temp:.1f} °F (No-Go below 40 °F)."
    if temp < 50:
        return "Caution", f"Temperature reached {temp:.1f} °F (Caution from 40 °F to below 50 °F)."
    return "Go", f"Temperature stayed at or above 50 °F."


def rate_roofing(probability, precipitation):
    if probability is not None:
        if probability > 50:
            return "No-Go", f"Rain probability reached {probability:.0f}% (No-Go above 50%)."
        if probability > 20:
            return "Caution", f"Rain probability reached {probability:.0f}% (Caution above 20%)."
        return "Go", f"Rain probability stayed at or below 20%."
    if precipitation is None:
        return "Data unavailable", "Rain probability and precipitation data are missing."
    if precipitation > 0.10:
        return "No-Go", f"Precipitation reached {precipitation:.3f} in (No-Go above 0.10 in)."
    if precipitation > 0:
        return "Caution", f"Precipitation reached {precipitation:.3f} in (Caution above 0 in)."
    return "Go", "No precipitation was forecast for this hour."


def aggregate(ratings):
    available = [item["rating"] for item in ratings if item["rating"] != "Data unavailable"]
    if not ratings or not available:
        return "Data unavailable", None, True
    if "No-Go" in available:
        result = "No-Go"
    elif "Caution" in available:
        result = "Caution"
    elif len(available) == len(ratings):
        result = "Go"
    else:
        return "Data unavailable", sum(100 if x == "Go" else 50 if x == "Caution" else 0 for x in available) / len(available), True
    percent = sum(100 if x == "Go" else 50 if x == "Caution" else 0 for x in available) / len(available)
    return result, percent, len(available) != len(ratings)


def weather_label(code):
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "Unknown conditions"
    if code == 0: return "Clear"
    if code in (1, 2): return "Mainly clear / partly cloudy"
    if code == 3: return "Overcast"
    if code in (45, 48): return "Fog"
    if code in (51, 53, 55, 56, 57): return "Drizzle"
    if code in (61, 63, 65, 66, 67): return "Rain"
    if code in (71, 73, 75, 77): return "Snow"
    if code in (80, 81, 82): return "Rain showers"
    if code in (85, 86): return "Snow showers"
    if code in (95, 96, 99): return "Thunderstorm (forecast code)"
    return "Unknown conditions"


def weather_icon(code):
    try: code = int(code)
    except (TypeError, ValueError): return "·"
    if code == 0: return "☀️"
    if code == 1: return "🌤️"
    if code == 2: return "⛅"
    if code == 3: return "☁️"
    if code in (45, 48): return "🌫️"
    if code in (51, 53, 55, 56, 57): return "🌦️"
    if code in (61, 63, 65, 66, 67, 80, 81, 82): return "🌧️"
    if code in (71, 73, 75, 77, 85, 86): return "❄️"
    if code in (95, 96, 99): return "⛈️"
    return "·"


def convert_temp(value, units):
    if value is None: return "—"
    if units == "metric": return f"{(value - 32) * 5 / 9:.1f} °C"
    return f"{value:.1f} °F"


def convert_wind(value, units):
    if value is None: return "—"
    return f"{value * 1.609344:.1f} km/h" if units == "metric" else f"{value:.1f} mph"


def convert_rain(value, units):
    if value is None: return "—"
    return f"{value * 25.4:.2f} mm" if units == "metric" else f"{value:.3f} in"


class CalendarPicker(Toplevel):
    def __init__(self, parent, initial, minimum, maximum, callback):
        super().__init__(parent)
        self.title("Choose starting date")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.minimum, self.maximum, self.callback = minimum, maximum, callback
        self.month = initial.replace(day=1)
        self.body = ttk.Frame(self, padding=10)
        self.body.grid(sticky="nsew")
        self.draw()

    def draw(self):
        for child in self.body.winfo_children(): child.destroy()
        ttk.Button(self.body, text="‹", width=3, command=lambda: self.shift(-1)).grid(row=0, column=0)
        ttk.Label(self.body, text=self.month.strftime("%B %Y"), font=("TkDefaultFont", 11, "bold")).grid(row=0, column=1, columnspan=5, padx=8)
        ttk.Button(self.body, text="›", width=3, command=lambda: self.shift(1)).grid(row=0, column=6)
        for col, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            ttk.Label(self.body, text=name, width=4, anchor="center").grid(row=1, column=col, pady=(8, 3))
        first = self.month.weekday()
        days = (self.month.replace(month=12, day=31).day if self.month.month == 12 else self.month.replace(month=self.month.month + 1, day=1).day - 1)
        for day in range(1, days + 1):
            chosen = self.month.replace(day=day)
            state = "normal" if self.minimum <= chosen <= self.maximum else "disabled"
            ttk.Button(self.body, text=str(day), width=4, state=state, command=lambda d=chosen: self.choose(d)).grid(row=2 + (first + day - 1) // 7, column=(first + day - 1) % 7, padx=1, pady=1)

    def shift(self, amount):
        month = self.month.month - 1 + amount
        self.month = self.month.replace(year=self.month.year + month // 12, month=month % 12 + 1)
        self.draw()

    def choose(self, chosen):
        self.callback(chosen.isoformat())
        self.destroy()


class MapCanvas(Canvas):
    TILE = 256

    def __init__(self, master, app, **kwargs):
        super().__init__(master, background="#e7edf0", highlightthickness=0, **kwargs)
        self.app = app
        self.zoom = 4
        self.center = DEFAULT_SITE
        self.pin = DEFAULT_SITE
        self.drag_start = None
        self.tile_images = {}
        self.tile_pending = set()
        self.tile_error = ""
        self.tile_dir = Path.home() / ".cache" / "jobsite_weather_planner" / "tiles"
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self.click)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<KeyPress-plus>", lambda _e: self.zoom_by(1))
        self.bind("<KeyPress-equal>", lambda _e: self.zoom_by(1))
        self.bind("<KeyPress-minus>", lambda _e: self.zoom_by(-1))
        self.bind("<KeyPress-Left>", lambda _e: self.move_pin(-0.05, 0))
        self.bind("<KeyPress-Right>", lambda _e: self.move_pin(0.05, 0))
        self.bind("<KeyPress-Up>", lambda _e: self.move_pin(0, 0.05))
        self.bind("<KeyPress-Down>", lambda _e: self.move_pin(0, -0.05))

    def project(self, lat, lon):
        n = 2 ** self.zoom
        x = (lon + 180) / 360 * n * self.TILE
        lat = max(-85.0511, min(85.0511, lat))
        y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * self.TILE
        return x, y

    def unproject(self, x, y):
        n = 2 ** self.zoom * self.TILE
        lon = x / n * 360 - 180
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
        return lat, lon

    def view_origin(self):
        cx, cy = self.project(*self.center)
        return cx - self.winfo_width() / 2, cy - self.winfo_height() / 2

    def redraw(self):
        if not self.winfo_exists(): return
        self.delete("all")
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        ox, oy = self.view_origin()
        start_x, end_x = int(ox // self.TILE), int((ox + width) // self.TILE)
        start_y, end_y = int(oy // self.TILE), int((oy + height) // self.TILE)
        n = 2 ** self.zoom
        for ty in range(start_y, end_y + 1):
            for tx in range(start_x, end_x + 1):
                if ty < 0 or ty >= n: continue
                wrapped_x = tx % n
                key = (self.zoom, wrapped_x, ty)
                px, py = tx * self.TILE - ox, ty * self.TILE - oy
                image = self.tile_images.get(key)
                if image:
                    self.create_image(px, py, image=image, anchor="nw")
                else:
                    self.create_rectangle(px, py, px + self.TILE, py + self.TILE, fill="#e5ebed", outline="#d8e0e4")
                    self.request_tile(key)
        px, py = self.project(*self.pin)
        sx, sy = px - ox, py - oy
        self.create_oval(sx - 10, sy - 10, sx + 10, sy + 10, fill="#a43d3c", outline="white", width=3)
        self.create_oval(sx - 3, sy - 3, sx + 3, sy + 3, fill="white", outline="")
        self.create_rectangle(6, height - 27, 205, height - 5, fill="#ffffff", outline="#dce4e8")
        self.create_text(12, height - 16, text="© OpenStreetMap contributors", anchor="w", fill="#334b5a", font=("TkDefaultFont", 8))
        self.create_text(width - 10, 10, text="Click to place pin · drag to pan · scroll to zoom", anchor="ne", fill="#18374a", font=("TkDefaultFont", 9, "bold"))
        if self.tile_error and not self.tile_images:
            self.create_rectangle(width * .12, height * .34, width * .88, height * .68, fill="#ffffff", outline="#c9d5da", width=2)
            message = "Map tiles could not be loaded. Check your connection and certificate trust."
            if "CERTIFICATE_VERIFY_FAILED" in self.tile_error:
                message = "TLS certificate verification failed while loading map tiles."
            self.create_text(width / 2, height * .46, text=message, width=width * .68, justify="center", fill=COLORS["ink"], font=("TkDefaultFont", 11, "bold"))
            self.create_text(width / 2, height * .55, text="Use “Retry map tiles” after fixing the connection.", fill=COLORS["muted"], font=("TkDefaultFont", 9))
        elif self.tile_error:
            self.create_rectangle(6, 6, min(width - 6, 335), 29, fill="#fff3d8", outline="#ead9b9")
            self.create_text(12, 17, text="Some map tiles are unavailable · retry from site panel", anchor="w", fill="#735212", font=("TkDefaultFont", 8, "bold"))

    def request_tile(self, key):
        if key in self.tile_pending or self.tile_error: return
        self.tile_pending.add(key)
        z, x, y = key
        cache_path = self.tile_dir / str(z) / str(x) / f"{y}.png"
        def load():
            data = None
            failure = ""
            try:
                if cache_path.exists(): data = cache_path.read_bytes()
                else:
                    req = urllib.request.Request(f"https://tile.openstreetmap.org/{z}/{x}/{y}.png", headers={"User-Agent": "JobsiteWeatherPlanner/1.0 (desktop map)"})
                    with urllib.request.urlopen(req, timeout=8, context=tls_context()) as response: data = response.read()
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    cache_path.write_bytes(data)
            except Exception as error:
                failure = str(error)
            if data:
                self.after(0, lambda: self.install_tile(key, data))
            elif failure:
                self.after(0, lambda e=failure: self.tile_failed(key, e))
            else:
                self.after(0, lambda: self.tile_pending.discard(key))
        threading.Thread(target=load, daemon=True).start()

    def install_tile(self, key, data):
        try:
            import base64
            image = __import__("tkinter").PhotoImage(data=base64.b64encode(data).decode("ascii"))
            self.tile_images[key] = image
        except Exception as error:
            self.tile_error = str(error)
        self.tile_pending.discard(key)
        self.redraw()

    def tile_failed(self, key, error):
        self.tile_pending.discard(key)
        if not self.tile_error:
            self.tile_error = error
        self.redraw()

    def retry_tiles(self):
        self.tile_error = ""
        self.tile_pending.clear()
        self.redraw()

    def click(self, event):
        self.focus_set()
        self.drag_start = (event.x, event.y, self.center)

    def drag(self, event):
        if not self.drag_start: return
        sx, sy, old_center = self.drag_start
        ox, oy = self.project(*old_center)
        lat, lon = self.unproject(ox - (event.x - sx), oy - (event.y - sy))
        self.center = (lat, lon)
        self.redraw()

    def release(self, event):
        if not self.drag_start: return
        sx, sy, old_center = self.drag_start
        moved = abs(event.x - sx) + abs(event.y - sy)
        self.drag_start = None
        if moved < 5:
            ox, oy = self.view_origin()
            lat, lon = self.unproject(event.x + ox, event.y + oy)
            self.place_pin(lat, lon)

    def place_pin(self, lat, lon):
        if not (MIN_LAT <= lat <= MAX_LAT and MIN_LON <= lon <= MAX_LON):
            self.app.set_status("Select a point within the contiguous US bounds (24–50° N, 125–66° W).", "Caution")
            return
        self.pin = (lat, lon)
        self.center = (lat, lon)
        self.redraw()
        self.app.location_changed(lat, lon)

    def move_pin(self, dlon, dlat):
        self.place_pin(max(MIN_LAT, min(MAX_LAT, self.pin[0] + dlat)), max(MIN_LON, min(MAX_LON, self.pin[1] + dlon)))

    def zoom_by(self, delta, event=None):
        cursor_location = None
        if event is not None:
            origin_x, origin_y = self.view_origin()
            cursor_location = self.unproject(event.x + origin_x, event.y + origin_y)
        self.zoom = max(3, min(12, self.zoom + delta))
        if cursor_location is not None:
            point_x, point_y = self.project(*cursor_location)
            center_x = point_x - event.x + self.winfo_width() / 2
            center_y = point_y - event.y + self.winfo_height() / 2
            self.center = self.unproject(center_x, center_y)
        self.redraw()

    def wheel(self, event):
        if event.delta:
            self.zoom_by(1 if event.delta > 0 else -1, event)


class PlannerApp:
    def __init__(self, root: Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1420x1050")
        self.root.minsize(1050, 760)
        self.root.configure(background=COLORS["canvas"])
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self.configure_styles()
        self.config_path = settings_path()
        self.preferences = self.read_preferences()
        self.site = tuple(self.preferences.get("site", DEFAULT_SITE))
        self.site_name = self.preferences.get("site_name", "Star, Idaho")
        self.site_state = self.preferences.get("site_state", "Idaho")
        self.timezone_name = self.preferences.get("timezone", "America/Boise")
        self.site_elevation = None
        self.forecast = None
        self.days = []
        self.selected_date = None
        self.busy = False
        self.fetch_generation = 0
        self.latest_success = self.preferences.get("last_forecast")
        self.last_rating_snapshot = self.preferences.get("last_ratings", {})
        self.reverse_lock = threading.Lock()
        self.rating_changes = {}
        self.hour_rows = []
        try: initial_local_date = datetime.now(ZoneInfo(self.timezone_name)).date()
        except (ZoneInfoNotFoundError, ValueError): initial_local_date = datetime.now(timezone.utc).date()
        self.date_var = StringVar(value=self.preferences.get("date", initial_local_date.isoformat()))
        self.start_var = StringVar(value=self.preferences.get("start", "07:00"))
        self.end_var = StringVar(value=self.preferences.get("end", "17:00"))
        self.units_var = StringVar(value=self.preferences.get("units", "us"))
        self.activity_vars = {name: BooleanVar(value=self.preferences.get("activities", {}).get(name, True)) for name in ACTIVITIES}
        self.status_var = StringVar(value="Ready to load forecast")
        self.freshness_var = StringVar(value="Forecast has not been loaded")
        self.site_var = StringVar(value="")
        self.date_error_var = StringVar(value="")
        self.schedule_error_var = StringVar(value="")
        self.selected_day_label = StringVar(value="Select a forecast day")
        self.selected_day_status = StringVar(value="Forecast details appear here")
        self.summary_vars = {key: StringVar(value="Data unavailable") for key in ("temp", "wind", "rain", "precip", "timing", "freeze", "wind_duration", "hazard", "reason")}
        self.build_ui()
        self.map.pin = self.site
        self.map.center = self.site
        self.root.after(200, self.map.redraw)
        self.root.after(350, self.load_forecast)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def configure_styles(self):
        self.style.configure("TFrame", background=COLORS["canvas"])
        self.style.configure("Panel.TFrame", background=COLORS["paper"], relief="solid", borderwidth=1)
        self.style.configure("TLabel", background=COLORS["canvas"], foreground=COLORS["ink"], font=("TkDefaultFont", 10))
        self.style.configure("Muted.TLabel", foreground=COLORS["muted"])
        self.style.configure("Title.TLabel", font=("TkDefaultFont", 22, "bold"), foreground=COLORS["ink"])
        self.style.configure("Header.TLabel", font=("TkDefaultFont", 12, "bold"), foreground=COLORS["ink"])
        self.style.configure("Panel.TLabel", background=COLORS["paper"])
        self.style.configure("PanelHeader.TLabel", background=COLORS["paper"], font=("TkDefaultFont", 11, "bold"), foreground=COLORS["ink"])
        self.style.configure("TButton", padding=(10, 6))
        self.style.configure("Primary.TButton", background=COLORS["navy"], foreground="white", font=("TkDefaultFont", 10, "bold"))
        self.style.map("Primary.TButton", background=[("active", COLORS["teal"])])
        self.style.configure("Treeview", rowheight=28, font=("TkDefaultFont", 9), background="white", fieldbackground="white")
        self.style.configure("Treeview.Heading", font=("TkDefaultFont", 9, "bold"), background="#edf2f4")

    def read_preferences(self):
        try: return json.loads(self.config_path.read_text())
        except Exception: return {}

    def site_today(self):
        try: return datetime.now(ZoneInfo(self.timezone_name)).date()
        except (ZoneInfoNotFoundError, ValueError): return datetime.now(timezone.utc).date()

    def save_preferences(self):
        data = {
            "site": self.site, "site_name": self.site_name, "site_state": self.site_state,
            "timezone": self.timezone_name, "date": self.date_var.get(), "start": self.start_var.get(),
            "end": self.end_var.get(), "units": self.units_var.get(),
            "activities": {name: var.get() for name, var in self.activity_vars.items()},
            "last_ratings": self.last_rating_snapshot, "last_forecast": self.latest_success,
        }
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(json.dumps(data, indent=2))
        except OSError:
            self.set_status("Preferences could not be saved to the local settings file.", "Caution")

    def build_ui(self):
        page = ttk.Frame(self.root)
        page.pack(fill=BOTH, expand=True)
        self.page_canvas = Canvas(page, background=COLORS["canvas"], highlightthickness=0, yscrollincrement=20)
        page_scrollbar = ttk.Scrollbar(page, orient=VERTICAL, command=self.page_canvas.yview)
        self.page_canvas.configure(yscrollcommand=page_scrollbar.set)
        self.page_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        page_scrollbar.pack(side=RIGHT, fill=Y)
        outer = ttk.Frame(self.page_canvas, padding=(20, 14))
        self.page_window = self.page_canvas.create_window((0, 0), window=outer, anchor="nw")
        outer.bind("<Configure>", self.update_page_scrollregion)
        self.page_canvas.bind("<Configure>", self.resize_page_content)
        header = ttk.Frame(outer)
        header.pack(fill=X, pady=(0, 12))
        ttk.Label(header, text="Jobsite Weather Planner", style="Title.TLabel").pack(side=LEFT)
        ttk.Label(header, text="WEATHER PLANNING · ASSUMPTIONS ONLY", foreground=COLORS["teal"], font=("TkDefaultFont", 9, "bold")).pack(side=RIGHT, anchor="s")

        controls = ttk.LabelFrame(outer, text="Plan your jobsite week", padding=10)
        controls.pack(fill=X, pady=(0, 10))
        row = ttk.Frame(controls); row.pack(fill=X)
        self.labeled_entry(row, "Starting date", self.date_var, 12, self.open_calendar)
        self.labeled_entry(row, "Work starts · local", self.start_var, 7)
        self.labeled_entry(row, "Work ends · local", self.end_var, 7)
        ttk.Label(row, text="Display units").pack(side=LEFT, padx=(8, 4))
        units = ttk.Combobox(row, textvariable=self.units_var, values=("us", "metric"), state="readonly", width=11)
        units.pack(side=LEFT, padx=(0, 10)); units.bind("<<ComboboxSelected>>", lambda _e: self.render())
        ttk.Label(row, text="Activities").pack(side=LEFT, padx=(5, 4))
        for name in ACTIVITIES:
            ttk.Checkbutton(row, text=f"{ACTIVITY_ICONS[name]} {name}", variable=self.activity_vars[name], command=self.on_activities_changed).pack(side=LEFT, padx=4)
        ttk.Button(row, text="Refresh forecast", style="Primary.TButton", command=self.load_forecast).pack(side=RIGHT, padx=(6, 0))
        ttk.Button(row, text="Choose date…", command=self.open_calendar).pack(side=RIGHT)
        ttk.Label(controls, textvariable=self.date_error_var, foreground="#a43d3c").pack(anchor="w")
        ttk.Label(controls, textvariable=self.schedule_error_var, foreground="#a43d3c").pack(anchor="w")
        ttk.Label(controls, text="Date range: previous 10 local calendar days through 15 days ahead · Past dates use forecast output, not observed history · Work hours use the site's timezone.", style="Muted.TLabel").pack(anchor="w", pady=(3, 0))

        location = ttk.LabelFrame(outer, text="Choose the jobsite · click the map to place the pin", padding=8)
        location.pack(fill=X, pady=(0, 10))
        split = ttk.Panedwindow(location, orient="horizontal")
        split.pack(fill=X, expand=False)
        map_frame = ttk.Frame(split, height=350); map_frame.pack_propagate(False)
        self.map = MapCanvas(map_frame, self, height=350, width=850, takefocus=True)
        self.map.pack(fill=BOTH, expand=True)
        split.add(map_frame, weight=3)
        info = ttk.Frame(split, padding=(14, 6), width=310); info.pack_propagate(False)
        split.add(info, weight=1)
        ttk.Label(info, text="Selected jobsite", style="PanelHeader.TLabel").pack(anchor="w", pady=(4, 9))
        self.site_name_label = ttk.Label(info, text=self.site_name, style="PanelHeader.TLabel", wraplength=285)
        self.site_name_label.pack(anchor="w")
        self.site_state_label = ttk.Label(info, text=self.site_state, style="Muted.TLabel")
        self.site_state_label.pack(anchor="w", pady=(1, 10))
        self.coord_label = ttk.Label(info, text="", style="Panel.TLabel")
        self.coord_label.pack(anchor="w", pady=2)
        self.timezone_label = ttk.Label(info, text="", style="Panel.TLabel")
        self.timezone_label.pack(anchor="w", pady=2)
        self.elevation_label = ttk.Label(info, text="Elevation: Data unavailable", style="Panel.TLabel")
        self.elevation_label.pack(anchor="w", pady=2)
        ttk.Separator(info).pack(fill=X, pady=8)
        ttk.Label(info, text="Site details are looked up when available. Forecast access and map tiles need an internet connection.", style="Muted.TLabel", wraplength=275).pack(anchor="w")
        zoom_controls = ttk.Frame(info)
        zoom_controls.pack(anchor="w", pady=(8, 0))
        ttk.Label(zoom_controls, text="Map zoom").pack(side=LEFT, padx=(0, 8))
        ttk.Button(zoom_controls, text="−", width=3, command=lambda: self.map.zoom_by(-1)).pack(side=LEFT, padx=2)
        ttk.Button(zoom_controls, text="+", width=3, command=lambda: self.map.zoom_by(1)).pack(side=LEFT, padx=2)
        ttk.Button(info, text="Retry map tiles", command=self.map.retry_tiles).pack(anchor="w", pady=(8, 0))
        self.site_var.set(self.site_name)
        self.update_site_labels()

        results_head = ttk.Frame(outer); results_head.pack(fill=X, pady=(2, 5))
        ttk.Label(results_head, text="Seven-day outlook", style="Header.TLabel").pack(side=LEFT)
        ttk.Label(results_head, textvariable=self.freshness_var, style="Muted.TLabel").pack(side=RIGHT)
        self.status_label = ttk.Label(outer, textvariable=self.status_var, padding=(9, 7), background="#edf2f4", foreground=COLORS["muted"])
        self.status_label.pack(fill=X, pady=(0, 7))
        self.day_frame = ttk.Frame(outer); self.day_frame.pack(fill=X)
        legend = ttk.Frame(outer); legend.pack(fill=X, pady=(7, 8))
        ttk.Label(legend, text="Rating key:  Go 100% workability  ·  Caution 50%  ·  No-Go 0%  ·  Data unavailable = required field missing", style="Muted.TLabel").pack(anchor="w")

        detail = ttk.LabelFrame(outer, text="Selected day · hourly work-window conditions", padding=8)
        detail.pack(fill=BOTH, expand=True, pady=(0, 8))
        detail_head = ttk.Frame(detail); detail_head.pack(fill=X, pady=(0, 6))
        ttk.Label(detail_head, textvariable=self.selected_day_label, style="Header.TLabel").pack(side=LEFT)
        ttk.Label(detail_head, textvariable=self.selected_day_status, style="Muted.TLabel").pack(side=RIGHT)
        metrics = ttk.Frame(detail); metrics.pack(fill=X, pady=(0, 7))
        for col, (key, label) in enumerate((("temp", "High / low"), ("wind", "Peak wind / gust"), ("rain", "Peak rain probability"), ("precip", "Precipitation"), ("timing", "Rain timing"), ("freeze", "Freezing hours"), ("wind_duration", "Wind duration"), ("hazard", "Weather context"))):
            cell = ttk.Frame(metrics, padding=(5, 3)); cell.grid(row=0, column=col, sticky="nsew")
            ttk.Label(cell, text=label, style="Muted.TLabel").pack(anchor="w")
            ttk.Label(cell, textvariable=self.summary_vars[key], wraplength=150, justify=LEFT, font=("TkDefaultFont", 9, "bold")).pack(anchor="w", pady=(3, 0))
            metrics.columnconfigure(col, weight=1)
        self.ratings_frame = ttk.Frame(detail); self.ratings_frame.pack(fill=X, pady=(0, 7))
        columns = ("time", "temp", "wind", "gust", "rainp", "precip", "conditions", "crane", "concrete", "roofing")
        self.table = ttk.Treeview(detail, columns=columns, show="headings", height=8)
        headings = {"time":"Local time", "temp":"Temp", "wind":"Wind", "gust":"Gust", "rainp":"Rain %", "precip":"Precip", "conditions":"Weather", "crane":"🏗 Crane", "concrete":"🧱 Concrete", "roofing":"🏠 Roofing"}
        for col in columns:
            self.table.heading(col, text=headings[col])
            self.table.column(col, width=100 if col == "conditions" else 84, anchor="w", stretch=(col == "conditions"))
        self.table.column("time", width=85); self.table.pack(side=LEFT, fill=BOTH, expand=True)
        scroll = ttk.Scrollbar(detail, orient=VERTICAL, command=self.table.yview); scroll.pack(side=RIGHT, fill=Y); self.table.configure(yscrollcommand=scroll.set)
        self.table.tag_configure("Go", foreground=COLORS["Go"][0]); self.table.tag_configure("Caution", foreground=COLORS["Caution"][0]); self.table.tag_configure("No-Go", foreground=COLORS["No-Go"][0]); self.table.tag_configure("Data unavailable", foreground=COLORS["Data unavailable"][0])
        footer = ttk.Frame(outer); footer.pack(fill=X)
        ttk.Label(footer, text="Planning guidance only. Verify crane limits, concrete procedures, and roofing requirements with project documents and qualified personnel.", foreground="#735212", wraplength=840).pack(side=LEFT, anchor="w")
        actions = ttk.Frame(footer); actions.pack(side=RIGHT)
        ttk.Button(actions, text="Save PDF…", command=self.export_pdf).pack(side=LEFT, padx=3)
        ttk.Button(actions, text="Export CSV…", command=self.export_csv).pack(side=LEFT, padx=3)
        ttk.Button(actions, text="Copy summary", command=self.copy_summary).pack(side=LEFT, padx=3)
        self.install_wheel_handlers(self.root)

    def install_wheel_handlers(self, widget):
        # Bind each real widget directly. A global `all` binding is skipped by some
        # native Tk/macOS input paths, especially for trackpads and embedded canvases.
        widget.bind("<MouseWheel>", self.route_wheel, add="+")
        widget.bind("<Button-4>", self.route_wheel, add="+")
        widget.bind("<Button-5>", self.route_wheel, add="+")
        for child in widget.winfo_children():
            self.install_wheel_handlers(child)

    def update_page_scrollregion(self, _event=None):
        self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))

    def resize_page_content(self, event):
        self.page_canvas.itemconfigure(self.page_window, width=event.width)
        self.update_page_scrollregion()

    def route_wheel(self, event):
        try:
            target = self.root.winfo_containing(event.x_root, event.y_root)
        except Exception:
            target = None
        if target is None:
            target = event.widget
        inside_map = False
        inside_app = False
        while target is not None:
            if target is self.map:
                inside_map = True
                inside_app = True
                break
            if target is self.root:
                inside_app = True
                break
            target = getattr(target, "master", None)
        if not inside_app:
            return "break"
        if inside_map:
            map_event = SimpleNamespace(
                x=event.x_root - self.map.winfo_rootx(),
                y=event.y_root - self.map.winfo_rooty(),
            )
            if getattr(event, "num", None) == 4:
                self.map.zoom_by(1, map_event)
            elif getattr(event, "num", None) == 5:
                self.map.zoom_by(-1, map_event)
            else:
                self.map.wheel(SimpleNamespace(delta=getattr(event, "delta", 0), x=map_event.x, y=map_event.y))
            return "break"
        if getattr(event, "num", None) == 4:
            direction = -1
        elif getattr(event, "num", None) == 5:
            direction = 1
        elif event.delta:
            delta = event.delta
            # Windows reports 120 units per wheel notch; macOS and trackpads
            # commonly report small signed deltas.
            amount = max(1, int(abs(delta) / 120))
            direction = -amount if delta > 0 else amount
        else:
            return "break"
        self.page_canvas.yview_scroll(direction, "units")
        return "break"

    def labeled_entry(self, parent, label, variable, width, command=None):
        box = ttk.Frame(parent); box.pack(side=LEFT, padx=(0, 8))
        ttk.Label(box, text=label, style="Muted.TLabel").pack(anchor="w")
        entry = ttk.Entry(box, textvariable=variable, width=width)
        entry.pack(anchor="w")
        if command:
            entry.bind("<Double-Button-1>", lambda _e: command())
        return entry

    def open_calendar(self):
        try: initial = date.fromisoformat(self.date_var.get())
        except ValueError: initial = self.site_today()
        today = self.site_today()
        CalendarPicker(self.root, initial, today - timedelta(days=10), today + timedelta(days=15), self.set_date)

    def set_date(self, value):
        self.date_var.set(value)
        self.load_forecast()

    def parse_selection(self):
        selected = date.fromisoformat(self.date_var.get().strip())
        today = self.site_today()
        if selected < today - timedelta(days=10) or selected > today + timedelta(days=15):
            raise ValueError(f"Choose a date from {(today - timedelta(days=10)).isoformat()} through {(today + timedelta(days=15)).isoformat()}.")
        start, end = parse_time(self.start_var.get()), parse_time(self.end_var.get())
        if end <= start: raise ValueError("Work end must be later than work start on the same local day.")
        if self.units_var.get() not in ("us", "metric"): raise ValueError("Choose US customary or metric units.")
        return selected, start, end

    def request_url(self, selected):
        params = {
            "latitude": f"{self.site[0]:.6f}", "longitude": f"{self.site[1]:.6f}",
            "timezone": "auto", "temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "precipitation_unit": "inch",
            "past_days": "10", "forecast_days": "16",
            "hourly": "temperature_2m,precipitation_probability,precipitation,wind_speed_10m,wind_gusts_10m,apparent_temperature,relative_humidity_2m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,weather_code",
        }
        return BASE_URL + "?" + urllib.parse.urlencode(params)

    def load_forecast(self):
        if self.busy: return
        try:
            selected, _start, _end = self.parse_selection()
            self.date_error_var.set(""); self.schedule_error_var.set("")
        except ValueError as error:
            message = str(error)
            if "Work end" in message or "time data" in message or "format" in message:
                self.schedule_error_var.set(message); self.date_error_var.set("")
            else:
                self.date_error_var.set(message); self.schedule_error_var.set("")
            self.set_status("Correct the highlighted planning input before refreshing.", "Caution")
            return
        self.save_preferences()
        self.busy = True; self.fetch_generation += 1
        generation = self.fetch_generation
        self.set_status("Connecting to Open-Meteo…" if self.forecast is None else "Refreshing forecast; current results remain visible.", "loading")
        self.freshness_var.set("Loading forecast…")
        url = self.request_url(selected)
        threading.Thread(target=self.fetch_worker, args=(url, selected, generation), daemon=True).start()

    def fetch_worker(self, url, selected, generation):
        try:
            data = request_json(url)
            if data.get("error"): raise RuntimeError(data.get("reason", "The forecast provider rejected this request."))
            if not data.get("hourly", {}).get("time"): raise RuntimeError("The forecast response contained no hourly timestamps.")
            retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
            data["_retrieved_at"] = retrieved
            data["_selected_date"] = selected.isoformat()
            self.root.after(0, lambda: self.finish_fetch(data, None, generation))
        except Exception as error:
            self.root.after(0, lambda e=str(error): self.finish_fetch(None, e, generation))

    def finish_fetch(self, data, error, generation):
        if generation != self.fetch_generation: return
        self.busy = False
        if error:
            requested_date = self.date_var.get()
            same_existing = bool(self.forecast and self.forecast.get("latitude") == self.site[0] and self.forecast.get("longitude") == self.site[1] and self.forecast.get("_selected_date") == requested_date)
            if same_existing:
                self.set_status(f"Refresh failed; showing the last successful forecast as cached. {error}", "Caution")
                self.freshness_var.set(f"Cached · retrieved {self.forecast.get('_retrieved_at', 'time unavailable')}")
            elif self.latest_success and self.latest_success.get("latitude") == self.site[0] and self.latest_success.get("longitude") == self.site[1] and self.latest_success.get("_selected_date") == requested_date:
                self.forecast = self.latest_success
                self.prepare_days()
                self.set_status(f"Network unavailable; showing cached forecast. {error}", "Caution")
                self.freshness_var.set(f"Cached · retrieved {self.forecast.get('_retrieved_at', 'time unavailable')}")
                self.render()
            else:
                self.forecast = None
                self.days = []
                self.render()
                self.set_status(f"Forecast unavailable. Check your connection and retry. {error}", "No-Go")
                self.freshness_var.set("No successful forecast available")
            return
        self.forecast = data
        self.latest_success = data
        self.timezone_name = data.get("timezone") or ""
        self.site_elevation = safe_float(data.get("elevation"))
        try: ZoneInfo(self.timezone_name)
        except (ZoneInfoNotFoundError, ValueError): self.timezone_name = ""
        self.prepare_days()
        self.resolve_site_name()
        self.compare_ratings()
        self.render()
        self.set_status("Forecast loaded." if not self.partial_data() else "Forecast loaded with missing or invalid fields flagged.", "Go" if not self.partial_data() else "Caution")
        self.freshness_var.set(self.freshness_text())
        self.save_preferences()

    def partial_data(self):
        if self.forecast is None: return True
        hourly = self.forecast.get("hourly", {})
        times = hourly.get("time") or []
        if not times: return True
        for key in ("temperature_2m", "precipitation_probability", "precipitation", "wind_speed_10m", "wind_gusts_10m"):
            values = hourly.get(key) or []
            invalid = len(values) < len(times) or any(validate_value(key, value) is None for value in values[:len(times)])
            if invalid and key not in ("precipitation_probability", "precipitation"):
                return True
        return False

    def freshness_text(self):
        retrieved = self.forecast.get("_retrieved_at", "")
        try: retrieved = datetime.fromisoformat(retrieved).astimezone().strftime("%b %d, %Y %I:%M %p %Z")
        except Exception: pass
        return f"Retrieved {retrieved} · Provider update time not supplied"

    def resolve_site_name(self):
        lat, lon = self.site
        def worker():
            try:
                # Nominatim asks clients to keep reverse lookups at or below one per second.
                with self.reverse_lock:
                    now = time.monotonic()
                    delay = max(0.0, 1.05 - (now - getattr(self, "last_reverse_request", 0.0)))
                    if delay: time.sleep(delay)
                    self.last_reverse_request = time.monotonic()
                query = urllib.parse.urlencode({"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 10})
                info = request_json("https://nominatim.openstreetmap.org/reverse?" + query, timeout=10)
                address = info.get("address", {})
                state = address.get("state", "")
                city = address.get("city") or address.get("town") or address.get("village") or address.get("county")
                label = ", ".join(item for item in (city, state) if item) or info.get("display_name", "")
                if label: self.root.after(0, lambda: self.site_details(label, state, (lat, lon)))
            except Exception: pass
        threading.Thread(target=worker, daemon=True).start()

    def site_details(self, label, state, requested_site):
        if any(abs(a - b) > 1e-7 for a, b in zip(self.site, requested_site)): return
        self.site_name = label
        if state: self.site_state = state
        self.update_site_labels(); self.save_preferences()

    def location_changed(self, lat, lon):
        self.site = (lat, lon)
        self.site_name = "Looking up selected point…"
        self.site_state = "Contiguous United States"
        self.timezone_name = ""
        self.site_elevation = None
        self.forecast = None
        self.days = []
        self.render()
        self.update_site_labels()
        self.save_preferences()
        self.resolve_site_name()
        self.load_forecast()

    def update_site_labels(self):
        if not hasattr(self, "site_name_label"): return
        self.site_name_label.configure(text=self.site_name)
        self.site_state_label.configure(text=self.site_state)
        lat, lon = self.site
        self.coord_label.configure(text=f"Coordinates: {lat:.5f}° N, {abs(lon):.5f}° W")
        self.timezone_label.configure(text=f"Timezone: {self.timezone_name or 'Data unavailable'}")
        elev = f"{self.site_elevation:.0f} m" if self.site_elevation is not None else "Data unavailable"
        self.elevation_label.configure(text=f"Elevation: {elev}")

    def on_activities_changed(self):
        self.save_preferences()
        self.render()

    def prepare_days(self):
        if not self.forecast: return
        selected, start, end = self.parse_selection()
        hourly = self.forecast.get("hourly", {})
        raw_times = hourly.get("time", [])
        tz_name = self.forecast.get("timezone")
        try: zone = ZoneInfo(tz_name)
        except (ZoneInfoNotFoundError, TypeError): zone = None
        hourly_map = {}
        repeated_local_times = {}
        for index, raw in enumerate(raw_times):
            try:
                dt = datetime.fromisoformat(raw)
                if dt.tzinfo is None:
                    if zone is None: continue
                    occurrence_key = (raw[:10], raw[11:16])
                    fold = repeated_local_times.get(occurrence_key, 0)
                    repeated_local_times[occurrence_key] = fold + 1
                    dt = dt.replace(tzinfo=zone, fold=min(fold, 1))
                local = dt.astimezone(zone) if zone else dt
                hourly_map.setdefault(local.date().isoformat(), []).append((local, index))
            except Exception: continue
        self.days = []
        for offset in range(7):
            day_date = selected + timedelta(days=offset)
            key = day_date.isoformat()
            if key not in hourly_map: continue
            all_rows = []
            for local, index in hourly_map[key]:
                temp = hourly_value(hourly, "temperature_2m", index)
                wind = hourly_value(hourly, "wind_speed_10m", index)
                gust = hourly_value(hourly, "wind_gusts_10m", index)
                probability = hourly_value(hourly, "precipitation_probability", index)
                precip = hourly_value(hourly, "precipitation", index)
                apparent = hourly_value(hourly, "apparent_temperature", index)
                humidity = hourly_value(hourly, "relative_humidity_2m", index)
                code_values = hourly.get("weather_code") or []
                code = code_values[index] if index < len(code_values) else None
                # Contradictory wind pairs cannot safely produce a crane rating.
                if wind is not None and gust is not None and wind > gust:
                    wind = gust = None
                crane, crane_reason = rate_crane(wind, gust)
                concrete, concrete_reason = rate_concrete(temp)
                if probability == 0 and precip is not None and precip > 0:
                    probability = precip = None
                roofing, roofing_reason = rate_roofing(probability, precip)
                all_rows.append({"time": local, "index": index, "temp": temp, "wind": wind, "gust": gust,
                             "probability": probability, "precip": precip, "apparent": apparent, "humidity": humidity,
                             "code": code, "conditions": f"{weather_icon(code)} {weather_label(code)}" if code is not None else "· Data unavailable",
                             "ratings": {"Crane lifts": crane, "Concrete pours": concrete, "Roofing": roofing},
                             "reasons": {"Crane lifts": crane_reason, "Concrete pours": concrete_reason, "Roofing": roofing_reason}})
            # Keep every expected local work-hour in the table. A missing API timestamp is
            # represented explicitly as unavailable instead of silently shortening the day.
            by_clock = {}
            for row in all_rows: by_clock.setdefault(row["time"].strftime("%H:%M"), []).append(row)
            rows = []
            slot = datetime.combine(day_date, datetime_time(hour=start.hour))
            if start.minute:
                slot += timedelta(hours=1)
            while slot.time() < end:
                slot_clock = slot.strftime("%H:%M")
                if slot_clock >= start.strftime("%H:%M"):
                    candidates = []
                    if zone:
                        first = slot.replace(tzinfo=zone, fold=0)
                        second = slot.replace(tzinfo=zone, fold=1)
                        candidates.append(first)
                        if first.utcoffset() != second.utcoffset(): candidates.append(second)
                    else:
                        candidates.append(slot)
                    existing = by_clock.get(slot_clock, [])
                    for occurrence in range(len(candidates)):
                        if occurrence < len(existing):
                            rows.append(existing[occurrence])
                        else:
                            missing_time = candidates[occurrence]
                            unavailable = "Data unavailable"
                            rows.append({"time": missing_time, "index": None, "temp": None, "wind": None, "gust": None, "probability": None, "precip": None, "apparent": None, "humidity": None, "code": None, "conditions": "Data unavailable", "ratings": {name: unavailable for name in ACTIVITIES}, "reasons": {name: "Required forecast hour is missing." for name in ACTIVITIES}})
                slot += timedelta(hours=1)
            daily = self.forecast.get("daily", {})
            dts = daily.get("time") or []
            di = dts.index(key) if key in dts else None
            self.days.append({"date": day_date, "rows": rows, "all_rows": all_rows, "daily": daily, "daily_index": di})
        self.update_site_labels()

    def compare_ratings(self):
        key = f"{self.site[0]:.5f},{self.site[1]:.5f}|{self.date_var.get()}"
        current = {}
        for day in self.days:
            current[day["date"].isoformat()] = {name: aggregate([{ "rating": row["ratings"][name]} for row in day["rows"]])[0] for name in ACTIVITIES}
        old = self.last_rating_snapshot.get(key, {})
        self.rating_changes = {}
        for day_key, ratings in current.items():
            for name, rating in ratings.items():
                previous = old.get(day_key, {}).get(name)
                if previous and previous != rating: self.rating_changes[(day_key, name)] = (previous, rating)
        self.last_rating_snapshot[key] = current

    def render(self):
        if not hasattr(self, "day_frame"): return
        for child in self.day_frame.winfo_children(): child.destroy()
        for item in self.table.get_children(): self.table.delete(item)
        if not self.days:
            self.selected_day_label.set("No forecast hours for the selected date range")
            self.selected_day_status.set("Data unavailable")
            for variable in self.summary_vars.values(): variable.set("Data unavailable")
            for child in self.ratings_frame.winfo_children(): child.destroy()
            return
        for col in range(7): self.day_frame.columnconfigure(col, weight=1)
        for index, day in enumerate(self.days):
            card = ttk.Frame(self.day_frame, padding=8, relief="solid", borderwidth=1)
            card.grid(row=0, column=index, sticky="nsew", padx=3, pady=2)
            card.bind("<Button-1>", lambda _e, d=day["date"] : self.select_day(d))
            title = ttk.Label(card, text=day["date"].strftime("%a · %b %d"), font=("TkDefaultFont", 9, "bold"), background=COLORS["paper"])
            title.pack(anchor="w"); title.bind("<Button-1>", lambda _e, d=day["date"]: self.select_day(d))
            day_codes = [row["code"] for row in day["all_rows"] if row["code"] is not None]
            if day_codes:
                common_code = max(set(day_codes), key=day_codes.count)
                condition = ttk.Label(card, text=f"{weather_icon(common_code)} {weather_label(common_code)}", background=COLORS["paper"], foreground=COLORS["muted"], font=("TkDefaultFont", 8))
                condition.pack(anchor="w", pady=(2, 0))
                condition.bind("<Button-1>", lambda _e, d=day["date"]: self.select_day(d))
            for name in ACTIVITIES:
                if not self.activity_vars[name].get(): continue
                result, pct, incomplete = aggregate([{ "rating": row["ratings"][name]} for row in day["rows"]])
                color, bg, icon = COLORS[result]
                change = self.rating_changes.get((day["date"].isoformat(), name))
                label = f"{ACTIVITY_ICONS[name]} {icon} {name.split()[0]}: {result}"
                if pct is not None: label += f" · {pct:.0f}%"
                if incomplete: label += " *"
                if change: label += f" · was {change[0]}"
                row_label = ttk.Label(card, text=label, foreground=color, background=bg, padding=(4, 3), font=("TkDefaultFont", 8, "bold"))
                row_label.pack(fill=X, pady=(4, 0)); row_label.bind("<Button-1>", lambda _e, d=day["date"]: self.select_day(d))
            temps = [row["temp"] for row in day["all_rows"] if row["temp"] is not None]
            winds = [row["wind"] for row in day["all_rows"] if row["wind"] is not None]
            gusts = [row["gust"] for row in day["all_rows"] if row["gust"] is not None]
            ttk.Label(card, text=f"{convert_temp(max(temps), self.units_var.get())} high" if temps else "Temperature unavailable", background=COLORS["paper"], foreground=COLORS["muted"], font=("TkDefaultFont", 8)).pack(anchor="w", pady=(4, 0))
            ttk.Label(card, text=f"Wind {convert_wind(max(winds), self.units_var.get())} · gust {convert_wind(max(gusts), self.units_var.get())}", background=COLORS["paper"], foreground=COLORS["muted"], font=("TkDefaultFont", 8)).pack(anchor="w")
            for widget in card.winfo_children(): widget.bind("<Button-1>", lambda _e, d=day["date"]: self.select_day(d))
            self.install_wheel_handlers(card)
        if self.selected_date not in [day["date"] for day in self.days]: self.selected_date = self.days[0]["date"]
        self.select_day(self.selected_date, refresh=False)

    def select_day(self, day_date, refresh=True):
        self.selected_date = day_date
        data = next((item for item in self.days if item["date"] == day_date), None)
        if not data: return
        rows = data["rows"]
        all_rows = data["all_rows"]
        self.selected_day_label.set(day_date.strftime("%A, %B %d, %Y"))
        self.selected_day_status.set(f"{len(rows)} scheduled forecast hour(s) · local time")
        temps = [r["temp"] for r in all_rows if r["temp"] is not None]
        winds = [r["wind"] for r in all_rows if r["wind"] is not None]
        gusts = [r["gust"] for r in all_rows if r["gust"] is not None]
        probs = [r["probability"] for r in all_rows if r["probability"] is not None]
        precips = [r["precip"] for r in all_rows if r["precip"] is not None]
        daily, di = data["daily"], data["daily_index"]
        def daily_val(field):
            values = daily.get(field) or []
            return validate_value(field, values[di]) if di is not None and di < len(values) else None
        day_high, day_low = daily_val("temperature_2m_max"), daily_val("temperature_2m_min")
        day_precip, day_probability = daily_val("precipitation_sum"), daily_val("precipitation_probability_max")
        if day_high is None: day_high = max(temps) if temps else None
        if day_low is None: day_low = min(temps) if temps else None
        self.summary_vars["temp"].set(f"{convert_temp(day_high, self.units_var.get())} / {convert_temp(day_low, self.units_var.get())}" if day_high is not None and day_low is not None else "Data unavailable")
        self.summary_vars["wind"].set(f"{convert_wind(max(winds), self.units_var.get())} / {convert_wind(max(gusts), self.units_var.get())}" if winds and gusts else "Data unavailable")
        self.summary_vars["rain"].set(f"{day_probability:.0f}%" if day_probability is not None else (f"{max(probs):.0f}%" if probs else "Data unavailable"))
        self.summary_vars["precip"].set(convert_rain(day_precip, self.units_var.get()) if day_precip is not None else (convert_rain(sum(precips), self.units_var.get()) if precips else "Data unavailable"))
        wet = [row for row in all_rows if row["precip"] is not None and row["precip"] > 0]
        if wet:
            duration = len(wet)
            self.summary_vars["timing"].set(f"{wet[0]['time'].strftime('%I %p').lstrip('0')}–{(wet[-1]['time'] + timedelta(hours=1)).strftime('%I %p').lstrip('0')} · {duration} hr")
        else: self.summary_vars["timing"].set("No precipitation period forecast" if precips else "Data unavailable")
        cold = sum(1 for r in all_rows if r["temp"] is not None and r["temp"] < 32)
        work_cold = sum(1 for r in rows if r["temp"] is not None and r["temp"] < 32)
        self.summary_vars["freeze"].set(f"{cold} total · {work_cold} during work (<32°F)" if temps else "Data unavailable")
        work_winds = [r["wind"] for r in rows if r["wind"] is not None]
        work_gusts = [r["gust"] for r in rows if r["gust"] is not None]
        wind_stats = []
        if work_winds:
            wind_stats.append(f"Sustained ≥20: {sum(x >= 20 for x in work_winds)} hr; >25: {sum(x > 25 for x in work_winds)} hr")
        if work_gusts:
            wind_stats.append(f"Gust ≥25: {sum(x >= 25 for x in work_gusts)} hr; >30: {sum(x > 30 for x in work_gusts)} hr")
        self.summary_vars["wind_duration"].set("\n".join(wind_stats) if wind_stats else "Data unavailable")
        codes = [r["code"] for r in all_rows if r["code"] is not None]
        hazard_codes = []
        for code in codes:
            try:
                if int(code) in (45, 48, 95, 96, 99, 65, 67, 75, 86): hazard_codes.append(code)
            except (TypeError, ValueError): pass
        hazards = sorted(set(weather_label(code) for code in hazard_codes))
        self.summary_vars["hazard"].set(", ".join(hazards) if hazards else "No listed weather-code indicator")
        self.draw_ratings(rows, day_date)
        for row in rows:
            values = [row["time"].strftime("%I:%M %p").lstrip("0"), convert_temp(row["temp"], self.units_var.get()), convert_wind(row["wind"], self.units_var.get()), convert_wind(row["gust"], self.units_var.get()), f"{row['probability']:.0f}%" if row["probability"] is not None else "Data unavailable", convert_rain(row["precip"], self.units_var.get()), row["conditions"]]
            values.extend(row["ratings"][name] if self.activity_vars[name].get() else "Hidden" for name in ACTIVITIES)
            tag = next((rating for rating in row["ratings"].values() if rating in ("No-Go", "Caution")), "Go")
            if all(value == "Data unavailable" for value in row["ratings"].values()): tag = "Data unavailable"
            self.table.insert("", END, values=values, tags=(tag,))

    def draw_ratings(self, rows, day_date):
        for child in self.ratings_frame.winfo_children(): child.destroy()
        for name in ACTIVITIES:
            if not self.activity_vars[name].get(): continue
            rating, pct, incomplete = aggregate([{ "rating": row["ratings"][name]} for row in rows])
            reasons = [row["reasons"][name] for row in rows if row["ratings"][name] == "No-Go"]
            if not reasons: reasons = [row["reasons"][name] for row in rows if row["ratings"][name] == "Caution"]
            reason = reasons[0] if reasons else ("Required work-hour data is missing." if incomplete else "All available work hours are within the planning thresholds.")
            change = self.rating_changes.get((day_date.isoformat(), name))
            if change: reason += f" Rating changed from {change[0]} to {change[1]} since the prior successful forecast."
            color, bg, icon = COLORS[rating]
            item = ttk.Frame(self.ratings_frame, padding=6, relief="solid", borderwidth=1); item.pack(side=LEFT, fill=X, expand=True, padx=3)
            ttk.Label(item, text=f"{ACTIVITY_ICONS[name]} {icon} {name}: {rating}" + (f" · {pct:.0f}% workability" if pct is not None else ""), foreground=color, background=bg, font=("TkDefaultFont", 9, "bold")).pack(anchor="w", fill=X)
            ttk.Label(item, text=("Incomplete data; workability uses available hours only. " if incomplete else "") + reason, foreground=COLORS["muted"], wraplength=300, justify=LEFT, font=("TkDefaultFont", 8)).pack(anchor="w", pady=(3, 0))
            self.install_wheel_handlers(item)

    def set_status(self, message, kind="info"):
        if not hasattr(self, "status_label"):
            self.status_var.set(message); return
        color, bg = {"Go": (COLORS["Go"][0], COLORS["Go"][1]), "Caution": (COLORS["Caution"][0], COLORS["Caution"][1]), "No-Go": (COLORS["No-Go"][0], COLORS["No-Go"][1]), "loading": (COLORS["navy"], "#edf4f5"), "info": (COLORS["muted"], "#edf2f4")}.get(kind, (COLORS["muted"], "#edf2f4"))
        self.status_var.set(message)
        self.status_label.configure(foreground=color, background=bg)

    def report_text(self):
        lines = [APP_NAME, f"Site: {self.site_name} ({self.site[0]:.5f}, {self.site[1]:.5f})", f"Timezone: {self.timezone_name}", f"Period begins: {self.date_var.get()}", f"Work window: {self.start_var.get()}–{self.end_var.get()} local", f"Forecast retrieved: {self.forecast.get('_retrieved_at', 'unavailable') if self.forecast else 'unavailable'}", "Planning guidance only; confirm limits and procedures with qualified personnel.", ""]
        for day in self.days:
            lines.append(day["date"].strftime("%A %b %d, %Y"))
            for name in ACTIVITIES:
                result, pct, incomplete = aggregate([{ "rating": row["ratings"][name]} for row in day["rows"]])
                lines.append(f"  {name}: {result}" + (f" ({pct:.0f}% workability)" if pct is not None else "") + (" · incomplete data" if incomplete else ""))
            for row in day["rows"]:
                lines.append(f"  {row['time'].strftime('%I:%M %p')} | {convert_temp(row['temp'], self.units_var.get())} | wind {convert_wind(row['wind'], self.units_var.get())} gust {convert_wind(row['gust'], self.units_var.get())} | rain {row['probability'] if row['probability'] is not None else 'Data unavailable'}% | {convert_rain(row['precip'], self.units_var.get())}")
        return lines

    def export_csv(self):
        if not self.days:
            messagebox.showinfo(APP_NAME, "Load forecast data before exporting."); return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=(("CSV files", "*.csv"),), initialfile="jobsite-weather-forecast.csv")
        if not path: return
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow([APP_NAME, self.site_name, f"{self.site[0]:.5f},{self.site[1]:.5f}", self.timezone_name, self.forecast.get("_retrieved_at", "") if self.forecast else ""])
                writer.writerow(["Local time", "Temperature", "Wind", "Gust", "Rain probability", "Precipitation", "Conditions", *ACTIVITIES])
                for day in self.days:
                    for row in day["rows"]:
                        writer.writerow([row["time"].isoformat(), convert_temp(row["temp"], self.units_var.get()), convert_wind(row["wind"], self.units_var.get()), convert_wind(row["gust"], self.units_var.get()), row["probability"], convert_rain(row["precip"], self.units_var.get()), row["conditions"], *[row["ratings"][name] for name in ACTIVITIES]])
            self.set_status(f"CSV report saved to {path}", "Go")
        except OSError as error: messagebox.showerror(APP_NAME, f"Could not save CSV: {error}")

    def export_pdf(self):
        if not self.days:
            messagebox.showinfo(APP_NAME, "Load forecast data before exporting."); return
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=(("PDF files", "*.pdf"),), initialfile="jobsite-weather-forecast.pdf")
        if not path: return
        try:
            self.write_pdf(Path(path), self.report_text())
            self.set_status(f"PDF report saved to {path}", "Go")
        except OSError as error: messagebox.showerror(APP_NAME, f"Could not save PDF: {error}")

    @staticmethod
    def write_pdf(path, lines):
        pages = [lines[index:index + 47] for index in range(0, len(lines), 47)] or [[]]
        objects = {}
        page_ids = []
        next_id = 4
        for page in pages:
            page_id, stream_id = next_id, next_id + 1
            next_id += 2
            page_ids.append(page_id)
            commands = ["BT", "/F1 9 Tf", "42 750 Td", "12 TL"]
            for line in page:
                sanitized = line.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")[:150]
                commands.append(f"({sanitized}) Tj")
                commands.append("T*")
            commands.append("ET")
            stream = "\n".join(commands).encode("latin-1")
            objects[page_id] = f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>".encode()
            objects[stream_id] = f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        kids = " ".join(f"{item} 0 R" for item in page_ids)
        objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
        objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
        data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for index in range(1, next_id):
            offsets.append(len(data)); data.extend(f"{index} 0 obj\n".encode()); data.extend(objects[index]); data.extend(b"\nendobj\n")
        xref = len(data)
        data.extend(f"xref\n0 {next_id}\n0000000000 65535 f \n".encode())
        for offset in offsets[1:]: data.extend(f"{offset:010d} 00000 n \n".encode())
        data.extend(f"trailer\n<< /Size {next_id} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
        path.write_bytes(data)

    def copy_summary(self):
        text = "\n".join(self.report_text()[:20])
        self.root.clipboard_clear(); self.root.clipboard_append(text)
        self.set_status("Forecast summary copied to the clipboard.", "Go")

    def close(self):
        self.save_preferences()
        self.root.destroy()


def main():
    root = Tk()
    PlannerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
