"""What citizens report about bikes that stand in the way or are broken, as three different forms send it."""

import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

CENTRE = (50.05, 8.65)
DISTRICT_SHIFT = {"centre": 0.0, "north": 0.035, "south": -0.035}
"""Degrees of latitude from the centre."""
NAMES = ("anna  MÜLLER", "Jonas Weber ", " Léa Dubois", "omar haddad", "Mia  Schulz", "Tim O'Neil")
SOURCES = ("sticker", "newsletter", "map+app")
TROUBLES = ("brake does not work", "chain is off", "tyre is flat", "stands on the pavement", "lies in the river")


def station_place(at: int, district: str) -> tuple[float, float]:
    """Latitude and longitude of the station with this number in its district: two rows of four."""
    north = CENTRE[0] + DISTRICT_SHIFT[district] + 0.004 * (1 if at % 8 < 4 else -1)
    return round(north, 5), round(CENTRE[1] + 0.012 * (at % 4 - 1.5), 5)


def reports_write(
    folder: Path, stations: Sequence[tuple], last: datetime, *, count: int = 400, bikes: int = 300
) -> None:
    """Names are written by hand, dates come in two formats, and a report is sometimes sent twice."""
    import numpy as np

    random = np.random.default_rng(23)
    rows = []
    for number in range(1, count + 1):
        station_id, station, _, _, latitude, longitude = stations[int(random.integers(len(stations)))]
        received = last - timedelta(minutes=int(random.integers(60 * 24 * 120)))
        typed = random.random()
        cut = int(random.integers(2, len(station) - 1))
        name = str(NAMES[int(random.integers(len(NAMES)))])
        bike = int(random.integers(1, bikes + 1)) if random.random() < 0.97 else 9_000 + number
        photos = {"photos": int(random.integers(0, 4))} if random.random() < 0.8 else {}
        row = {
            "report_id": number,
            "received": received.strftime("%d.%m.%Y %H:%M" if number % 3 else "%Y-%m-%dT%H:%M"),
            "channel": str(random.choice(["A", "W", "P"], p=[0.5, 0.3, 0.2])),
            "reporter": name,
            "email": f"{name.split()[0].title()}.{number % 60}@example.com",
            "phone": f"+49 170 {int(random.integers(1_000_000, 9_999_999))}",
            # Written as heard: a letter is missing, or everything is in capitals.
            "place": station[:cut] + station[cut + 1 :] if typed < 0.4 else station.upper() if typed < 0.5 else station,
            "latitude": round(latitude + float(random.normal(0, 0.001)), 6),
            "longitude": round(longitude + float(random.normal(0, 0.0015)), 6),
            "message": f"{random.choice(['Bike', 'bike no.', 'BIKE'])} {bike}: "
            f"{TROUBLES[int(random.integers(len(TROUBLES)))]}{random.choice(['', ', pls collect'])}",
            "waited_minutes": int(random.gamma(2, 15)) if number % 50 else 5_000,
            "rating_answer": int(random.integers(1, 6)) if random.random() < 0.7 else None,
            "rating_speed": int(random.integers(1, 6)) if random.random() < 0.7 else None,
            "details": json.dumps({"app": {"version": f"4.{int(random.integers(0, 6))}"}, **photos}),
            "page": f"https://bikes.example.com/report?station={station_id}&utm_source={SOURCES[number % 3]}",
        }
        # Some come without a date that can be read.
        rows += [{**row, "received": "yesterday"} if number % 40 == 0 else row] * (2 if number % 25 == 0 else 1)
    pl.DataFrame(rows, infer_schema_length=None).write_csv(folder / "reports.csv")

    north, east = CENTRE
    square = [(east - 0.02, north), (east, north), (east, north + 0.01), (east - 0.02, north + 0.01)]
    shore = [(east - 0.03, north - 0.05), (east + 0.03, north - 0.05), (east, north - 0.03)]
    outline = ", ".join(f"{x} {y}" for x, y in [*shore, shore[0]])
    zones = {
        "zone": ["Old town", "Lake shore"],
        "shape": [json.dumps({"type": "Polygon", "coordinates": [[*square, square[0]]]}), f"POLYGON (({outline}))"],
    }
    pl.DataFrame(zones).write_csv(folder / "zones.csv")
