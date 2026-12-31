---
title: "Extend datenstrecke with a plugin"
description: "Add transform types, ops, checks, and connection types from a Python package of your own, with a complete example, and learn where the package has to be installed."
---

A plugin is a Python package that adds a transform type, an op, a check, or a connection type to datenstrecke.
In a flow, what it adds is written like anything that is built in, and it gets the same validation and, for the most part, a form in the Studio.

A plugin pays off when several projects need the same step. For one project, a [Python transform](python-steps.mdx) does the same with less work, and needs nothing on the server.

## What a plugin can add

Each class of a plugin derives from a base class of the engine. An entry point in the `pyproject.toml` of the package names the module with the class, and importing the module registers it:

| To add | Entry point group | Derive from | Selected in a flow by |
| --- | --- | --- | --- |
| A transform type | `datenstrecke.transforms` | `BaseLazyTransform` for one that is only a Polars plan, otherwise `BaseTransform`, both in `datenstrecke.transforms` | Its field `type` |
| An op for `query` transforms | `datenstrecke.ops` | `BaseBuiltOp` in `datenstrecke.ops.base` | The name of its own field |
| A check | `datenstrecke.checks` | `BaseCheck` in `datenstrecke.checks` | The name of its own field |
| A connection type | `datenstrecke.connections` | `BaseFileConnection` in `datenstrecke.connections.types.files` for files, otherwise `BaseConnection` in `datenstrecke.connections.types` | Its field `type` |

The fields of a class are its settings. They are [Pydantic](https://docs.pydantic.dev) fields: a field without a default is required, and its `description` is the help text in the form.
A connection type names its secret fields in `secrets`. When any other field changes, the server asks for the secrets again, so that nobody can send them to another address. Name the fields that lead nowhere else in `tuning`, such as `tuning = ("root", "timeout")`.

The built-in types are written the same way, so the folders `transforms`, `ops`, `checks`, and `connections/types` of [the package](https://github.com/AnH0ang/datenstrecke/tree/main/datenstrecke) hold more examples.

## Write a plugin

The package `datenstrecke-calendar` adds one of each. It has the following files, next to an empty `src/datenstrecke_calendar/__init__.py`:

```toml title="pyproject.toml"
[project]
name = "datenstrecke-calendar"
version = "1.0.0"
requires-python = ">=3.12"
dependencies = ["datenstrecke>=0.3"]

[project.entry-points."datenstrecke.transforms"]
fill_days = "datenstrecke_calendar.fill_days"

[project.entry-points."datenstrecke.ops"]
weekday = "datenstrecke_calendar.weekday"

[project.entry-points."datenstrecke.checks"]
every_day = "datenstrecke_calendar.every_day"

[project.entry-points."datenstrecke.connections"]
share = "datenstrecke_calendar.share"

[build-system]
requires = ["uv_build>=0.14,<0.15"]
build-backend = "uv_build"
```

The transform type `fill_days` adds the days that a table lacks:

```python title="src/datenstrecke_calendar/fill_days.py"
from collections.abc import Mapping
from importlib.metadata import version
from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.core.expressions import Context, Frames
from datenstrecke.ops.fields import Column
from datenstrecke.transforms import DATA, BaseLazyTransform


class FillDays(BaseLazyTransform):
    """Adds a row for each day that is missing. Its other columns are null."""

    type: Literal["fill_days"] = "fill_days"
    on: Column = Field(description="The column with the day")

    def compile(self, inputs: Frames, context: Context) -> Frames:
        rows, day = inputs[DATA], pl.col(self.on)
        days = rows.select(pl.date_ranges(day.min(), day.max(), "1d").alias(self.on)).explode(self.on).drop_nulls()
        return {DATA: days.join(rows, on=self.on, how="left", maintain_order="left")}

    def code_hash(self, files: Mapping[str, str]) -> str:
        return version("datenstrecke-calendar")
```

- The check of a flow calls `compile` with tables that have columns and no rows, so it must also work without rows.
- The first sentence of the docstring is what the Studio says about the type.
- `code_hash` makes a new version of the package rebuild what the transform wrote. See [Release a new version](#release-a-new-version).
- The transform has one input and one output, both with the port `data`. For other ports, set `takes` and `gives`, as in `takes = {"data": Port(), "holidays": Port(required=False)}`.

The op `weekday` is a step for `query` transforms. Its calls go through `kit`, so that `datenstrecke export` can also write them down as code:

```python title="src/datenstrecke_calendar/weekday.py"
from typing import Any

from pydantic import Field

from datenstrecke.core.family import BaseSpec
from datenstrecke.ops.base import BaseBuiltOp
from datenstrecke.ops.fields import Column, NewColumn
from datenstrecke.ops.kit import Kit


class Weekday(BaseSpec):
    column: Column = Field(description="The column with the day")
    into: NewColumn = Field(default="weekday", description="The new column: 1 is Monday and 7 is Sunday")


class WeekdayOp(BaseBuiltOp):
    weekday: Weekday = Field(description="Adds the day of the week as a number")

    def build(self, kit: Kit) -> Any:
        settings = self.weekday
        return kit.lf.with_columns(kit.pl.col(settings.column).dt.weekday().alias(settings.into))
```

The check `every_day` fails when a day is missing. All checks of a dataset share one aggregation, and `verdict` gets the values of it:

```python title="src/datenstrecke_calendar/every_day.py"
from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.checks import BaseCheck, Subject
from datenstrecke.checks.base import Verdict
from datenstrecke.ops.fields import Column


class EveryDay(BaseCheck):
    every_day: Column = Field(description="A column with the day. No day is missing between its first and its last")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        day = pl.col(self.every_day)
        return {"missing": (day.max() - day.min()).dt.total_days() + 1 - day.n_unique()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        missing = values["missing"] or 0
        return Verdict.of(missing == 0, f"{missing} days are missing" if missing else "", missing)
```

The connection type `share` reads and writes files on a network share:

```python title="src/datenstrecke_calendar/share.py"
from typing import Literal

from pydantic import Field

from datenstrecke.connections.types.files import BaseFileConnection


class Share(BaseFileConnection):
    """A folder of the network share, which every worker mounts at /mnt/share."""

    type: Literal["share"] = "share"
    folder: str = Field(description="The folder on the share")

    def base(self) -> str:
        return f"/mnt/share/{self.folder}"
```

A flow uses them by their names:

```yaml title="flows/visits.yaml"
datasets:
  visits:
    connection: project
    path: visits.csv
    options: {try_parse_dates: true}

  visits_by_day:
    checks:
      - every_day: day

transforms:
  fill_visits:
    type: fill_days
    inputs: {data: visits}
    outputs: {data: visits_by_day}
    on: day

  add_weekday:
    type: query
    inputs: {data: visits_by_day}
    outputs: {data: visits_by_weekday}
    ops:
      - weekday: {column: day}
```

## Install a plugin

A plugin has to be installed in two places, because two programs read a flow:

| Where | Why | How |
| --- | --- | --- |
| In the Python environment of each project that uses it | Checks, previews, and builds run there. | [Add it as a package](../concepts/projects.md#the-python-environment) in the Studio, or with `uv add` on a laptop. |
| In the environment of the server, for the API and for every worker | The server reads flows itself: to validate them when somebody saves, to list what is in them, and to describe the forms of the Studio. | Build an image of your own, as shown below. |

On a laptop, the environment of the project is enough.

If the server lacks the plugin, it refuses to save a flow that uses it, with a message such as `Unknown type fill_days`. If only the project lacks it, the flow can be saved, and its check and its builds fail with the same message. Use the same version in both places.

A package that can't be imported is left out, and everything else goes on working. The check of each project says which package it is and why, and so do the logs of the server. A flow that uses what the package adds gets an error.

The image of the server takes a package in three lines:

```dockerfile title="Dockerfile"
FROM ghcr.io/anh0ang/datenstrecke:VERSION
USER root
RUN uv pip install --python /opt/venv --no-cache datenstrecke-calendar==1.0.0
USER app
```

Replace `VERSION` with the release that you run, such as `v0.3.0`. Then put the name of your image in the place of the original one, at the top of `docker-compose.yml` or in `image` of the values of the Helm chart. Each update of datenstrecke needs a new image.

:::warning

On the server, a plugin runs with the access of the server, which includes its secrets and the data of every project. Install only packages that you trust. For the same reason, nobody can install a plugin on the server from the Studio.

:::

## Use a plugin in the Studio

| Added by the plugin | In the Studio |
| --- | --- |
| A transform type | It's in the menu of the **Add** button, under **From packages**, with its name, the first sentence of its docstring, and a plain icon. The inspector has its ports and a form for its fields. |
| A connection type | It's in the list of types under **Others**, with a form for its fields. |
| An op | Write it in the YAML of the transform. The query builder then shows the step with a form for its fields. |
| A check | Write it in the YAML of the dataset. The results show like those of any other check. |

After you installed another version on the server, reload the page.

## Release a new version

A build reuses a snapshot as long as nothing that decides its content has changed. The settings of a transform count, but the engine doesn't know the code of a plugin:

- **For a transform type**, `code_hash` can return the version of the package, as in the example. Each new version then rebuilds what these transforms write.
- **For an op**, there is no such hook. After a version that computes something else, [force a build](../operate/builds.mdx) of the transforms that use it.
- **For a check**, the result for a snapshot is kept. The new version judges the next snapshot, or the same one once you change the settings of the check.

A new field needs a default, or the flows that exist become invalid.
The base classes can change with a release of datenstrecke as long as its version is below 1.0. Test a plugin against a new release before you update the server.

## Related pages

- See [Write a Python transform](python-steps.mdx) for code that belongs to one project.
- See [The Python environment](../concepts/projects.md#the-python-environment) for the packages of a project.
- See [Architecture](../self-hosting/architecture.md) for what runs where.
