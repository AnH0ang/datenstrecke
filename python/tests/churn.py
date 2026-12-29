"""Data for the churn example: customers who leave when they are new, on a free plan or not interested."""

from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

FIRST, LAST = date(2025, 1, 1), date(2026, 12, 25)


def churn_seed(folder: Path, customers: int, seed: int = 7) -> None:
    """Writes `crm/customers.parquet` and one file of events, as `examples/churn/flows` reads them."""
    random = np.random.default_rng(seed)
    numbers = np.arange(1, customers + 1)
    plans = random.choice(["free", "basic", "pro"], customers, p=[0.5, 0.3, 0.2])
    signup = [date(2022, 1, 1) + timedelta(days=int(day)) for day in random.integers(0, 1_400, customers)]
    interest = random.gamma(2.0, 1.0, customers) * np.select([plans == "pro", plans == "basic"], [1.6, 1.1], 0.8)
    tenure = np.array([(LAST - day).days for day in signup])
    risk = 1.0 - 0.75 * interest - 0.0009 * (tenure - 900) + np.where(plans == "free", 0.6, 0.0)
    churned = random.random(customers) < 1 / (1 + np.exp(-risk))
    people = pl.DataFrame(
        {
            "customer_id": numbers,
            "email": [f"customer{number}@example.com" for number in numbers],
            "plan": plans,
            "country": random.choice(["DE", "AT", "CH", "FR", "NL"], customers, p=[0.45, 0.15, 0.15, 0.15, 0.1]),
            "signup_date": signup,
            "churned": churned,
        }
    )

    counts = random.poisson(interest * np.where(churned, 9, 12))
    # Most customers who left were quiet for some weeks before the end, and some who stay are quiet as well.
    quiet = random.random(customers) < np.where(churned, 0.45, 0.12)
    until = np.repeat(np.where(quiet, random.uniform(0.75, 0.99, customers), 1.0), counts)
    seconds = random.random(counts.sum()) * until * (LAST - FIRST).days * 86_400
    kinds = random.choice(["view", "click", "purchase"], counts.sum(), p=[0.6, 0.28, 0.12])
    events = pl.DataFrame(
        {
            "customer_id": np.repeat(numbers, counts),
            "ts": seconds.astype(int) * 1_000_000,
            "kind": kinds,
            "amount": np.where(kinds == "purchase", random.gamma(2.0, 18.0, counts.sum()).round(2), 0.0),
        }
    ).with_columns(ts=pl.lit(datetime.combine(FIRST, datetime.min.time())) + pl.col("ts").cast(pl.Duration("us")))

    for path, frame in {"crm/customers.parquet": people, "events/all.parquet": events.sort("ts")}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        frame.write_parquet(folder / path)
