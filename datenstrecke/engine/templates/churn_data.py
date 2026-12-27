"""The demo data of the churn example."""

from datetime import date, datetime, timedelta
from pathlib import Path

import polars as pl


def churn_seed(folder: Path, customers: int = 5_000, seed: int = 7) -> None:
    """Synthetic customers whose churn depends on activity, tenure and plan, plus noise."""
    import numpy as np

    random = np.random.default_rng(seed)
    first, last = date(2025, 1, 1), date(2026, 12, 25)
    identifiers = np.arange(1, customers + 1)
    plans = random.choice(["free", "basic", "pro"], customers, p=[0.5, 0.3, 0.2])
    signup = [date(2022, 1, 1) + timedelta(days=int(day)) for day in random.integers(0, 1_400, customers)]
    interest = random.gamma(2.0, 1.0, customers) * np.where(plans == "pro", 1.6, np.where(plans == "basic", 1.1, 0.8))
    tenure = np.array([(last - day).days for day in signup])
    risk = 1.0 - 0.75 * interest - 0.0009 * (tenure - 900) + np.where(plans == "free", 0.6, 0.0)
    churned = random.random(customers) < 1 / (1 + np.exp(-risk))
    folder.joinpath("crm").mkdir(parents=True, exist_ok=True)
    folder.joinpath("events").mkdir(parents=True, exist_ok=True)
    pl.DataFrame(
        {
            "customer_id": identifiers,
            "email": [f"customer{number}@example.com" for number in identifiers],
            "plan": plans,
            "country": random.choice(["DE", "AT", "CH", "FR", "NL"], customers, p=[0.45, 0.15, 0.15, 0.15, 0.1]),
            "signup_date": signup,
            "churned": churned,
        }
    ).write_parquet(folder / "crm" / "customers.parquet")

    counts = random.poisson(interest * np.where(churned, 9, 12))
    owner = np.repeat(identifiers, counts)
    span = (last - first).days * 86_400
    # Most customers who churned stop some weeks before the end, and some who stay are quiet as well.
    quiet = random.random(customers) < np.where(churned, 0.45, 0.12)
    until = np.repeat(np.where(quiet, random.uniform(0.75, 0.99, customers), 1.0), counts)
    seconds = (random.random(owner.size) * span * until).astype(int)
    kinds = random.choice(["view", "click", "purchase"], owner.size, p=[0.6, 0.28, 0.12])
    amount = np.where(kinds == "purchase", np.round(random.gamma(2.0, 18.0, owner.size), 2), 0.0)
    start = datetime.combine(first, datetime.min.time())
    events = pl.DataFrame({"customer_id": owner, "second": seconds, "kind": kinds, "amount": amount}).select(
        "customer_id",
        (pl.lit(start) + pl.duration(seconds="second")).cast(pl.Datetime("us")).alias("ts"),
        "kind",
        "amount",
    )
    for year, part in events.sort("ts").group_by(pl.col("ts").dt.year(), maintain_order=True):
        part.write_parquet(folder / "events" / f"{year[0]}.parquet")
