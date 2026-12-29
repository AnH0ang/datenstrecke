"""The demo data of the bakery example: three years of what the tills of a few bakeries have sold."""

from datetime import date, timedelta
from pathlib import Path

import polars as pl

SHOPS = (
    ("Central Station", "station", 1.6, True), ("Market Square", "centre", 1.4, False),
    ("Old Town", "centre", 1.1, True), ("Business Park", "offices", 1.0, False),
    ("Law Courts", "offices", 0.7, False), ("Garden Estate", "homes", 0.9, True),
    ("Lakeside", "homes", 0.6, True), ("New Harbour", "homes", 0.8, True),
)  # fmt: skip
"""Name, surroundings, size, and whether it opens on Sundays. The last one is new."""
WEEK = {
    "station": (1.1, 1.05, 1.05, 1.1, 1.25, 0.9, 0.8),
    "centre": (0.85, 0.9, 0.95, 1.0, 1.2, 1.5, 0.9),
    "offices": (1.15, 1.2, 1.2, 1.15, 0.95, 0.35, 0.0),
    "homes": (0.75, 0.75, 0.8, 0.85, 1.05, 1.7, 1.6),
}
"""How busy each day of the week is, from Monday on."""
PRODUCTS = (
    ("Rolls", 0.55, 40, 150.0, 0.0), ("Pretzels", 0.95, 20, 60.0, 0.1), ("Croissants", 1.7, 15, 45.0, -0.15),
    ("Rye bread", 4.4, 8, 22.0, -0.1), ("Cheesecake", 3.6, 12, 16.0, 0.35),
)  # fmt: skip
"""Name, price, how many fit on a tray, sales on a usual day, and how much more of them is sold in summer."""


def bakery_seed(
    folder: Path, uploads: Path, *, months: int = 36, shops: int = len(SHOPS), last: date | None = None, seed: int = 5
) -> None:
    """Sales follow the shop, the weekday, the season, the holidays and the promotions, and grow slowly."""
    import numpy as np

    random = np.random.default_rng(seed)
    # The data ends yesterday, so that a new project is up to date.
    last = last or date.today() - timedelta(days=1)
    first = pl.select(pl.lit(last).dt.month_start().dt.offset_by(f"-{months}mo")).item()
    calendar = [first + timedelta(days=day) for day in range((last - first).days + 1)]
    for path in (folder / "lake/sales", uploads):
        path.mkdir(parents=True, exist_ok=True)

    chain = SHOPS[-shops:]
    opened = [first] * (shops - 1) + [last - timedelta(days=150)]
    pl.DataFrame(
        {
            "shop": [name for name, *_ in chain],
            "surroundings": [around for _, around, *_ in chain],
            "opened_on": opened,
            "open_on_sundays": [sundays for *_, sundays in chain],
        }
    ).write_csv(folder / "lake/shops.csv")
    products = [(name, price, tray) for name, price, tray, *_ in PRODUCTS]
    pl.DataFrame(products, schema=["product", "price", "tray"], orient="row").write_csv(folder / "lake/products.csv")

    # Every third week, one product costs less. The next promotions are planned already.
    monday = last + timedelta(days=7 - last.weekday())
    starts = [monday + timedelta(weeks=3 * turn) for turn in range(-(len(calendar) // 21), 3)]
    promotions = pl.DataFrame(
        {
            "product": [PRODUCTS[turn % len(PRODUCTS)][0] for turn in range(len(starts))],
            "first_day": starts,
            "last_day": [start + timedelta(days=5) for start in starts],
            "discount": random.choice([20, 30], len(starts)),
        }
    )
    promotions.write_csv(uploads / "promotions.csv")

    holidays = holidays_between(first.year, last.year + 1)
    free = np.array([day in holidays for day in calendar])
    eve = np.array([day + timedelta(days=1) in holidays for day in calendar])
    turn_of_year = np.array([day.timetuple().tm_yday for day in calendar])
    summer = -np.cos(2 * np.pi * (turn_of_year - 20) / 365)
    # Growth, and moods of the city that last for some weeks.
    growth = 1 + 0.06 * np.arange(len(calendar)) / 365
    mood = np.convolve(random.normal(0, 0.12, len(calendar) + 20), np.ones(21) / 21, mode="valid") + 1
    common = growth * mood * np.where(free, 0.55, 1.0) * np.where(eve, 1.3, 1.0)

    rows = []
    for (shop, around, size, sundays), begun in zip(chain, opened, strict=True):
        week = np.array([WEEK[around][day.weekday()] * (sundays or day.weekday() < 6) for day in calendar])
        for product, _, _, usual, warm in PRODUCTS:
            cheaper = np.zeros(len(calendar))
            for _, start, end, discount in promotions.filter(product=product).iter_rows():
                cheaper[[start <= day <= end for day in calendar]] = discount
            taste = random.uniform(0.75, 1.25)
            expected = usual * size * taste * week * common * (1 + warm * summer) * (1 + 0.022 * cheaper)
            sold = random.poisson(expected * random.gamma(60, 1 / 60, len(calendar)))
            rows.append(pl.DataFrame({"day": calendar, "shop": shop, "product": product, "sold": sold}))
            rows[-1] = rows[-1].filter(pl.col("day") >= begun)
    # A till only knows what it has sold, so a day without a sale has no row.
    sales = pl.concat(rows).filter(pl.col("sold") > 0).sort("day", "shop", "product")
    for year, part in sales.group_by(pl.col("day").dt.year(), maintain_order=True):
        part.write_parquet(folder / "lake/sales" / f"{year[0]}.parquet")


def holidays_between(first: int, last: int) -> set[date]:
    """The days that are free in all of Germany."""
    found = set()
    for year in range(first, last + 1):
        found |= {date(year, month, day) for month, day in ((1, 1), (5, 1), (10, 3), (12, 25), (12, 26))}
        found |= {easter(year) + timedelta(days=apart) for apart in (-2, 1, 39, 50)}
    return found


def easter(year: int) -> date:
    """Easter Sunday after Gauss, for the years until 2048."""
    moon = (19 * (year % 19) + 24) % 30
    return date(year, 3, 22) + timedelta(days=moon + (2 * (year % 4) + 4 * (year % 7) + 6 * moon + 5) % 7)
