"""The demo data of the bikeshare example: a year and a half of a small bike share, as its systems export it."""

import json
import sqlite3
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from datenstrecke.projects.templates.bikeshare_reports import reports_write, station_place

DISTRICTS = ("centre", "north", "south")
FAULTS = ("brake", "chain", "tyre", "light")
NOTES = {
    "low": ("Squeaks a little", "Still rides fine", "Looks a bit worn"),
    "normal": ("Rides badly", "Gets worse every day", "Hard to pedal"),
    "urgent": ("Dangerous, please lock it", "Does not stop in time", "Nobody can ride it"),
}
"""What people write into a ticket, by how bad it is."""
STATIONS = (
    "Central Station", "Town Hall", "Market Square", "Opera", "Old Bridge", "Museum Island", "Law Courts", "Exchange",
    "University", "Science Park", "North Gate", "Tram Depot", "Hospital", "Brewery", "Canal Lock", "Trade Fair",
    "City Forest", "Lido", "Rose Garden", "Stadium", "Observatory", "Vineyard", "South Beach", "Ferry Pier",
)  # fmt: skip


def bikeshare_seed(
    folder: Path, uploads: Path, *, days: int = 540, bikes: int = 300, last: date | None = None, seed: int = 11
) -> None:
    """Demand follows the weather, the weekday and the station. Bikes break by their age, their model and their use."""
    import numpy as np

    random = np.random.default_rng(seed)
    # The data ends yesterday, so that a new project is up to date.
    first = (last or date.today() - timedelta(days=1)) - timedelta(days=days - 1)
    calendar = [first + timedelta(days=day) for day in range(days)]
    for path in (folder / "lake/trips", folder / "lake/archive", folder / "lake/weather", folder / "fleet", uploads):
        path.mkdir(parents=True, exist_ok=True)

    holidays = {
        date(year, month, day).isoformat(): name
        for year in range(first.year, calendar[-1].year + 2)
        for month, day, name in ((1, 1, "New Year"), (5, 1, "Labour Day"), (10, 3, "Unity Day"), (12, 25, "Christmas"))
    }
    rows = [{"day": day, "name": name} for day, name in holidays.items()]
    (uploads / "holidays.json").write_text(json.dumps(rows, indent=2))

    # Weather, every three hours: one column per district, with gaps where a sensor was silent.
    season = np.array([day.timetuple().tm_yday for day in calendar])
    warmth = 11 - 9 * np.cos(2 * np.pi * (season - 20) / 365) + random.normal(0, 2.5, days)
    rain = np.where(random.random(days) < 0.3, random.gamma(1.4, 4.0, days), 0.0)
    hours = np.tile(np.arange(0, 24, 3), days)
    measured = np.repeat(warmth, 8) + 4 * np.sin((hours - 9) / 24 * 2 * np.pi)
    start = datetime.combine(first, time())
    weather = pl.DataFrame({"hour": np.arange(days * 8) * 3, "rain_mm": np.round(np.repeat(rain, 8) / 8, 2)}).select(
        (pl.lit(start) + pl.duration(hours="hour")).cast(pl.Datetime("us")).alias("measured_at"), "rain_mm"
    )
    for district, offset in zip(DISTRICTS, (1.5, -0.5, 0.0), strict=True):
        silent = random.random(days * 8) < 0.02
        silent[0] = False
        values = np.round(measured + offset + random.normal(0, 0.6, days * 8), 1)
        weather = weather.with_columns(pl.Series(district, values).set(pl.Series(silent), None))
    weather.write_ipc(folder / "lake/weather/hourly.arrow")

    # The fleet lives in a database, one for prod and a copy for the branches.
    numbers, models = np.arange(1, bikes + 1), random.choice(["city", "electric", "cargo"], bikes, p=[0.6, 0.3, 0.1])
    age = random.integers(30, 1_500, bikes)
    popular = random.gamma(3.0, 1.0, len(STATIONS)) + 0.8
    stations = [
        (100 + at, name, DISTRICTS[at // 8], 10 + int(4 * popular[at]), *station_place(at, DISTRICTS[at // 8]))
        for at, name in enumerate(STATIONS)
    ]
    fleet = [
        (int(number), str(model), (first - timedelta(days=int(old))).isoformat(), int(number % 25 == 0))
        for number, model, old in zip(numbers, models, age, strict=True)
    ]
    for name in ("prod", "dev"):
        fleet_write(folder / "fleet" / f"{name}.db", stations, fleet)
    reports_write(folder / "lake", stations, datetime.combine(calendar[-1], time(20)), bikes=bikes)

    # Trips per station and day. People commute in the centre and go to the lake on weekends.
    district, weekend = np.arange(len(STATIONS)) // 8, np.array([day.weekday() >= 5 for day in calendar])
    weekday_factor = np.where(weekend, np.array([0.6, 0.7, 1.7])[district][:, None], 1.0)
    free = np.array([day.isoformat() in holidays for day in calendar])
    pull = (0.3 + 0.045 * np.clip(warmth, 0, 25)) * np.where(rain > 3, 0.6, 1.0) * np.where(free, 0.5, 1.0)
    counts = random.poisson(1.5 * popular[:, None] * weekday_factor * pull)
    station, day = (np.repeat(index.ravel(), counts.ravel()) for index in np.indices(counts.shape))
    size = station.size
    second = np.clip(random.choice([8.0, 13.0, 17.5], size, p=[0.3, 0.3, 0.4]) + random.normal(0, 1.6, size), 0, 23.9)
    casual = random.random(size) < np.where(weekend[day], 0.5, 0.2)
    use = random.gamma(2.0, 1.0, bikes) + 0.3
    minutes = np.clip(4 + random.gamma(2.2, 6.0, size) * np.where(casual, 1.7, 1.0), 2, 600).astype(int)
    trips = (
        pl.DataFrame(
            {
                "bike_id": random.choice(numbers, size, p=use / use.sum()),
                "from_station": 100 + station,
                "to_station": 100 + random.choice(len(STATIONS), size, p=popular / popular.sum()),
                "offset": day * 86_400 + (second * 3_600).astype(int),
                "minutes": minutes,
                "rider": np.where(casual, "casual", "member"),
            }
        )
        .sort("offset")
        .with_row_index("trip_id", offset=1)
        .with_columns(
            pl.col("trip_id").cast(pl.Int64),
            (pl.lit(start) + pl.duration(seconds="offset")).cast(pl.Datetime("us")).alias("started_at"),
        )
    )
    switched = start + timedelta(days=int(days * 0.4))
    archive_write(trips.filter(pl.col("started_at") < switched + timedelta(days=7)), folder / "lake/archive")
    trips_write(trips.filter(pl.col("started_at") >= switched), folder / "lake/trips", random)

    # Repair tickets. Mechanics have not judged the newest ones yet.
    wear = 0.9 * (use - use.mean()) / use.std() + 0.5 * (age / 365 - 2) + np.where(models == "cargo", 0.7, 0.0)
    broken, when = np.nonzero(random.random((bikes, days)) < np.clip(0.0035 * np.exp(wear), 0, 0.2)[:, None])
    tickets, writer = [], np.random.default_rng(seed + 1)
    for number, (at, on) in enumerate(sorted(zip(broken, when, strict=True), key=lambda pair: pair[1]), start=1):
        several = random.choice([1, 2, 3], p=[0.6, 0.3, 0.1])
        faults = random.choice(FAULTS, several, replace=False, p=[0.3, 0.3, 0.25, 0.15])
        weight = 2.0 * ("brake" in faults) + 1.0 * ("chain" in faults) + 0.8 * len(faults) + random.normal(0, 0.45)
        priority = "low" if weight < 1.4 else "normal" if weight < 2.9 else "urgent"
        # Not everybody writes something, and some exaggerate.
        said = writer.choice(NOTES[priority if writer.random() < 0.8 else str(writer.choice(list(NOTES)))])
        judged = on < days - 14 or random.random() < 0.3
        opened = start + timedelta(days=int(on), seconds=int(random.integers(6 * 3_600, 22 * 3_600)))
        ticket = {
            "ticket_id": number,
            "bike_id": int(numbers[at]),
            "opened_at": opened.isoformat(),
            "faults": [str(fault) for fault in faults],
            "priority": priority if judged else None,
            "note": f"{said}. Left at {writer.choice(STATIONS)}." if writer.random() < 0.85 else None,
        }
        # The form of the app sometimes sends a ticket twice.
        tickets += [ticket] * (2 if number % 40 == 0 else 1)
    (folder / "lake/tickets.ndjson").write_text("".join(f"{json.dumps(ticket)}\n" for ticket in tickets))
    forecasts_write(folder / "lake/forecasts", counts, first, weeks=8)


def forecasts_write(folder: Path, counts: Any, first: date, weeks: int) -> None:
    """What was forecast in each of the last weeks. The older half came from a version that did not know the season."""
    import numpy as np

    folder.mkdir(parents=True, exist_ok=True)
    random, days = np.random.default_rng(5), counts.shape[1]
    for week in range(weeks, 0, -1):
        ahead = np.arange(days - 7 * week, days - 7 * week + 7)
        station, day = (index.ravel() for index in np.meshgrid(np.arange(len(STATIONS)), ahead, indexing="ij"))
        # Between the mean of the four weeks before and what came true, and too much from the older version.
        usual = np.mean([counts[station, day - 7 * back] for back in range(1, 5)], axis=0)
        near = (usual + counts[station, day]) / 2
        said = np.clip(near * (1.25 if week > weeks / 2 else 1.0) + random.normal(0, 0.8, station.size), 0, None)
        made = first + timedelta(days=int(ahead[0]) - 1)
        pl.DataFrame(
            {
                "station_id": 100 + station,
                "day": [first + timedelta(days=int(at)) for at in day],
                "made_on": [made] * station.size,
                "prediction": np.round(said, 2),
                "prediction_low": np.round(np.clip(said - 4, 0, None), 2),
                "prediction_high": np.round(said + 5, 2),
            }
        ).write_parquet(folder / f"{made}.parquet")


def fleet_write(path: Path, stations: list[tuple], bikes: list[tuple]) -> None:
    connection = sqlite3.connect(path)
    columns = "station_id INTEGER, name TEXT, district TEXT, docks INTEGER, latitude REAL, longitude REAL"
    connection.execute(f"CREATE TABLE stations ({columns})")
    connection.execute("CREATE TABLE bikes (bike_id INTEGER, model TEXT, in_service_since TEXT, retired INTEGER)")
    connection.executemany("INSERT INTO stations VALUES (?, ?, ?, ?, ?, ?)", stations)
    connection.executemany("INSERT INTO bikes VALUES (?, ?, ?, ?)", bikes)
    connection.commit()
    connection.close()


def archive_write(trips: pl.DataFrame, folder: Path) -> None:
    """The export of the system before: other names, another separator, and a duration in the place of an end."""
    trips.select(
        pl.col("trip_id").alias("TripNo"),
        pl.col("bike_id").alias("Bike"),
        pl.col("from_station").alias("From"),
        pl.col("to_station").alias("To"),
        pl.col("started_at").alias("Start"),
        pl.col("minutes").alias("Minutes"),
        pl.col("rider").replace_strict({"member": "PASS", "casual": "SINGLE"}).alias("Tariff"),
    ).write_csv(folder / "trips_final.csv", separator=";", datetime_format="%Y-%m-%d %H:%M:%S")


def trips_write(trips: pl.DataFrame, folder: Path, random: Any) -> None:
    """One file per month, with the mistakes of real data: clocks that go backwards, lost bikes and repeated rows."""
    chance = pl.Series("chance", random.random(trips.height))
    ended = pl.col("started_at") + pl.duration(minutes="minutes") * pl.when(chance < 0.004).then(-1).otherwise(1)
    sent = trips.select(
        "trip_id",
        pl.when(chance > 0.997).then(None).otherwise(pl.col("bike_id")).alias("bike_id"),
        "from_station",
        "to_station",
        "started_at",
        ended.alias("ended_at"),
        "rider",
    )
    sent = pl.concat([sent, sent.filter(pl.col("trip_id") % 250 == 0)]).sort("started_at", "trip_id")
    for month, part in sent.group_by(pl.col("started_at").dt.strftime("%Y-%m"), maintain_order=True):
        part.write_parquet(folder / f"{month[0]}.parquet")
