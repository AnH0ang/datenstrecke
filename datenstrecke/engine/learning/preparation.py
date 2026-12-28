"""The steps that turn feature columns into numbers, one for all columns that are prepared alike.

They are made either of the real classes, or of stand-ins that write the same calls down for the notebook of a version.
"""

from dataclasses import dataclass, replace
from importlib import import_module
from typing import Any

from datenstrecke.engine.code import Code
from datenstrecke.engine.learning.columns import Column, Kind
from datenstrecke.engine.learning.features import RARE

type Step = tuple[str, Any, list[str]]

MODULES = {
    "SimpleImputer": "sklearn.impute",
    "KFold": "sklearn.model_selection",
    "StratifiedKFold": "sklearn.model_selection",
    "make_pipeline": "sklearn.pipeline",
    "MinMaxScaler": "sklearn.preprocessing",
    "OneHotEncoder": "sklearn.preprocessing",
    "OrdinalEncoder": "sklearn.preprocessing",
    "RobustScaler": "sklearn.preprocessing",
    "StandardScaler": "sklearn.preprocessing",
    "TargetEncoder": "sklearn.preprocessing",
    "sql_encoder": "datenstrecke.engine.learning.encoders",
    "share_encoder": "datenstrecke.engine.learning.encoders",
    "word_encoder": "datenstrecke.engine.learning.encoders",
    "float": "builtins",
    "object": "builtins",
}
"""Where the names come from that a step is made of."""
SCALERS = {"standard": "StandardScaler", "min_max": "MinMaxScaler", "robust": "RobustScaler"}
ORDER: list[Kind] = ["number", "category", "date", "text"]
WORDS = 100

PARTS: dict[str, str] = {
    "year": "EXTRACT(YEAR FROM ?)",
    "quarter": "EXTRACT(QUARTER FROM ?)",
    "month": "EXTRACT(MONTH FROM ?)",
    "week": "EXTRACT(WEEK FROM ?)",
    "day": "EXTRACT(DAY FROM ?)",
    "day_of_year": "EXTRACT(DOY FROM ?)",
    "weekday": "EXTRACT(ISODOW FROM ?)",
    "weekend": "EXTRACT(ISODOW FROM ?) >= 6",
    "hour": "EXTRACT(HOUR FROM ?)",
    "minute": "EXTRACT(MINUTE FROM ?)",
}
LENGTHS: dict[str, int] = {
    "quarter": 4, "month": 12, "week": 52, "day": 31, "day_of_year": 366, "weekday": 7, "hour": 24, "minute": 60,
}  # fmt: skip
"""After how many steps a part of a date starts again."""
EMPTY, NOT_A_NUMBER = "? IS NULL", "? IS NULL OR ? = CAST('NaN' AS DOUBLE)"


class Tools:
    """The real classes and functions, each loaded when it is needed."""

    def __getattr__(self, name: str) -> Any:
        return getattr(import_module(MODULES[name]), name)


class Written:
    """Stand-ins that write down how they are called."""

    def __init__(self) -> None:
        self.used: set[str] = set()

    def __getattr__(self, name: str) -> Code:
        self.used.add(name)
        return Code(name)


@dataclass(frozen=True)
class Preparer:
    """Makes the steps for one estimator."""

    tools: Any
    table: Any
    """The rows to learn from, or their name."""
    package: str
    """Where the estimator comes from."""
    scaled: bool
    """Whether it compares columns with each other, so that numbers need the same size."""
    classes: bool
    """Whether it tells classes apart."""
    seed: int

    def steps(self, columns: list[Column]) -> list[Step]:
        """What a ColumnTransformer is made of."""
        groups: dict[str, list[Column]] = {}
        for column in columns:
            groups.setdefault(repr(replace(column, name="")), []).append(column)
        found: list[Step] = []
        for alike in sorted(groups.values(), key=lambda alike: ORDER.index(alike[0].kind)):
            for step, names in self.made(alike[0], [column.name for column in alike]):
                found.append((f"{alike[0].kind} {len(found) + 1}", step, names))
        return found

    def made(self, column: Column, names: list[str]) -> list[tuple[Any, list[str]]]:
        """The steps for columns that are prepared like this one."""
        way = column.way
        match column.kind:
            case "number":
                steps = [(self.joined(self.filled(column), self.scaler(column)), names)]
                empty = NOT_A_NUMBER
            case "category" if way.encode == "frequency":
                return [(self.shares(column, name), [name]) for name in names]
            case "category":
                return [(self.joined(self.filled(column), self.encoder(column), self.scaler(column)), names)]
            case "text":
                return [(self.tools.word_encoder(name, way.words or WORDS), [name]) for name in names]
            case "date":
                parts = self.tools.sql_encoder(names, self.formulas(column))
                steps = [(self.joined(parts, self.filled(column), self.scaler(column)), names)]
                empty = EMPTY
        return [*steps, (self.tools.sql_encoder(names, {"missing": empty}), names)] if way.flag else steps

    def joined(self, *steps: Any) -> Any:
        given = [step for step in steps if step is not None]
        return given[0] if len(given) == 1 else self.tools.make_pipeline(*given)

    def filled(self, column: Column) -> Any | None:
        way, category = column.way, column.kind == "category"
        if category and way.missing is None:
            return None
        constant = {} if column.fill is None else {"fill_value": column.fill}
        texts = {} if column.numeric or not category else {"missing_values": None}
        return self.tools.SimpleImputer(**texts, strategy=way.missing or "median", **constant, keep_empty_features=True)

    def scaler(self, column: Column) -> Any | None:
        if column.kind == "category" and column.way.encode in (None, "one_hot", "native"):
            return None
        chosen = column.way.scale or ("standard" if self.scaled else "none")
        return None if chosen == "none" else getattr(self.tools, SCALERS[chosen])()

    def encoder(self, column: Column) -> Any:
        unknown = {"handle_unknown": "use_encoded_value"}
        match column.way.encode:
            case "ordinal":
                return self.tools.OrdinalEncoder(**unknown, unknown_value=-1, encoded_missing_value=-2)
            case "target":
                # A row never sees its own label: each fifth is encoded by what the others say.
                folds = self.tools.StratifiedKFold if self.classes else self.tools.KFold
                return self.tools.TargetEncoder(
                    target_type="auto" if self.classes else "continuous",
                    cv=folds(5, shuffle=True, random_state=self.seed),
                )
            case "native" if self.package == "catboost":
                # It takes no categories with a decimal point.
                kind = self.tools.object
                return self.tools.OrdinalEncoder(**unknown, unknown_value=-1, encoded_missing_value=-2, dtype=kind)
            case "native" if self.package in ("lightgbm", "xgboost"):
                return self.tools.OrdinalEncoder(**unknown, unknown_value=self.tools.float("nan"))
            case _:
                return self.tools.OneHotEncoder(
                    handle_unknown="infrequent_if_exist", min_frequency=RARE, sparse_output=False
                )

    def shares(self, column: Column, name: str) -> Any:
        values = self.table.get_column(name)
        if column.fill is not None:
            values = values.fill_null(column.fill)
        elif column.way.missing:
            values = values.fill_null(values.drop_nulls().mode().min())
        return self.joined(self.filled(column), self.tools.share_encoder(values), self.scaler(column))

    def formulas(self, column: Column) -> dict[str, str]:
        parts, cycles = list(column.way.parts), list(column.way.cycles)
        if not parts and not cycles:
            clock: list[Any] = ["hour"] if column.clock else []
            # Trees cut a number wherever they like. The others need to know that December is next to January.
            if self.scaled:
                parts, cycles = ["year"], ["month", "weekday", *clock]
            else:
                parts = ["year", "month", "day", "weekday", *clock]
        found = {part.replace("_", " "): PARTS[part] for part in parts}
        for part in cycles:
            label, turn = part.replace("_", " "), f"{PARTS[part]} * 2 * PI() / {LENGTHS[part]}"
            found |= {f"{label} sine": f"SIN({turn})", f"{label} cosine": f"COS({turn})"}
        return found
