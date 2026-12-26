"""Starting points for a project. The example project of the repository is one of them."""

from datetime import date, datetime, timedelta
from pathlib import Path

import polars as pl

from datenstrecke.engine.errors import DefinitionError

PACKAGED = Path(__file__).parent / "template_files"
REPOSITORY = Path(__file__).parents[2]
SOURCE = "../.."
TEMPLATES = {"empty": "An empty project", "churn": "Customer churn: features, a model, an evaluation and scores"}
LEFT_OUT = {"data", ".venv", ".datenstrecke", "__pycache__"}

MANIFEST = """\
version: 1
project: {name}
description: ""
"""


def template_folder() -> Path:
    return PACKAGED if PACKAGED.exists() else REPOSITORY / "examples" / "churn"


def template_files(template: str, name: str, source: str | None = None) -> dict[str, str]:
    """The files of a new project. `source` is where the project's lockfile finds datenstrecke."""
    if template not in TEMPLATES:
        raise DefinitionError(f"No template {template}. Use one of: {', '.join(TEMPLATES)}")
    folder = template_folder()
    files = {
        path.relative_to(folder).as_posix(): path.read_text()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and not LEFT_OUT & set(path.relative_to(folder).parts) and path.name != ".DS_Store"
    }
    if template == "empty":
        kept = {path: text for path, text in files.items() if path in ("pyproject.toml", "uv.lock", ".gitignore")}
        files = {"datenstrecke.yaml": MANIFEST.format(name=name), **kept}
    else:
        files["datenstrecke.yaml"] = files["datenstrecke.yaml"].replace("project: churn", f"project: {name}")
    place = source or str(REPOSITORY)
    files["pyproject.toml"] = files["pyproject.toml"].replace('name = "churn"', f'name = "{name}"')
    files["pyproject.toml"] = files["pyproject.toml"].replace(f'path = "{SOURCE}"', f'path = "{place}"')
    files["uv.lock"] = files["uv.lock"].replace('name = "churn"', f'name = "{name}"')
    files["uv.lock"] = files["uv.lock"].replace(f'editable = "{SOURCE}/"', f'editable = "{place}"')
    files["uv.lock"] = files["uv.lock"].replace(f'editable = "{SOURCE}"', f'editable = "{place}"')
    return files


def template_seed(template: str, folder: Path) -> None:
    """Demo data for the templates that read some."""
    if template == "churn":
        churn_seed(folder / "lake")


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
