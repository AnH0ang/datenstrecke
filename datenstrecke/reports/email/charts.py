"""The numbers of a chart as a small table."""

from collections.abc import Sequence
from typing import Any

from datenstrecke.explorations.types.answer import ChartAnswer, Point
from datenstrecke.explorations.types.drawing import Drawing
from datenstrecke.reports.email.blocks import Figure, Grid, Head, Line
from datenstrecke.reports.email.words import NOTHING, figure, percent, place_label
from datenstrecke.reports.items.chart import ChartItem

MOST = 12
"""How many lines the table of a chart has. A longer one is no help in an email."""
MEASURES = {
    "count": "Number of rows",
    "sum": "Sum",
    "mean": "Mean",
    "median": "Median",
    "min": "Smallest",
    "max": "Largest",
    "distinct": "Different values",
}


def chart_block(item: ChartItem, answer: ChartAnswer) -> Figure | Grid:
    title = item.title or title_of(item, answer.every)
    match item.kind:
        case "figure":
            return figure_block(item, answer, title)
        case "scatter":
            return Grid(title, note=f"{answer.rows:,} rows, which only a drawing can show")
        case "heatmap":
            return cells(item, answer, title)
        case "box":
            return boxes(item, answer, title)
        case _:
            return bars(item, answer, title)


def figure_block(item: ChartItem, answer: ChartAnswer, title: str) -> Figure:
    """The number, and what it is compared with: the period before, and a goal."""
    found = {point.x: point.y for point in answer.points}
    nothing = 0.0 if item.measure in ("count", "sum") else None
    values = [found.get(place, nothing) for place in answer.places] if item.trend else [*found.values()]
    now, before = values[-1] if values else None, values[-2] if len(values) > 1 else None
    notes = []
    if item.trend and answer.places:
        notes.append(label(answer.places[-1], answer))
    if now is not None and before:
        change = percent((now - before) / abs(before))
        sign = "+" if now > before and change[0].isdigit() else ""
        notes.append(f"{sign}{change} from {label(answer.places[-2], answer)}")
    if item.references:
        goal = item.references[0]
        reached = f", {percent(now / goal.value)} of it" if now is not None and goal.value > 0 else ""
        notes.append(f"{goal.label or 'Goal'}: {figure(goal.value)}{reached}")
    return Figure(title, shown(now), " · ".join(notes))


def bars(item: ChartItem, answer: ChartAnswer, title: str) -> Grid:
    """A line for each place on the axis, with a column for each color."""
    found = {(point.x, point.series): point.y for point in answer.points}
    # A place without rows counts as 0, and has no mean.
    nothing = 0.0 if item.kind == "histogram" or item.measure in ("count", "sum") else None
    places, note = chosen(answer.places, answer.axis)
    lines = []
    for place in places:
        values = [found.get((place, name), nothing) for name in answer.series]
        whole = sum(value or 0 for value in values)
        texts = [percent((value or 0) / whole) if whole else NOTHING for value in values] if item.share else []
        lines.append(Line([label(place, answer), *(texts or map(shown, values))]))
    names = [Head(name or measured(item), number=True) for name in answer.series]
    goals = [f"{line.label or 'Line'}: {figure(line.value)}" for line in item.references]
    return Grid(title, [Head(item.x), *names], lines, " · ".join([*([note] if note else []), *goals]))


def cells(item: ChartItem, answer: ChartAnswer, title: str) -> Grid:
    """The strongest cells of a heat map, because all of them would be a table that is too wide."""
    known = [point for point in answer.points if point.y is not None]
    ranked = sorted(known, key=lambda point: point.y or 0, reverse=True)
    lines = [Line([row_label(point, answer), label(point.x, answer), shown(point.y)]) for point in ranked[:MOST]]
    note = f"The {MOST} highest of {len(ranked):,} values" if len(ranked) > MOST else ""
    return Grid(title, [Head(item.row), Head(item.x), Head(measured(item), number=True)], lines, note)


def boxes(item: ChartItem, answer: ChartAnswer, title: str) -> Grid:
    """How the values spread at each place."""
    found = {point.x: point for point in answer.points}
    places, note = chosen(answer.places, answer.axis)
    names = ("low", "q25", "y", "q75", "high")
    lines = [
        Line([label(place, answer), *(shown(getattr(found[place], name)) for name in names)])
        for place in places
        if place in found
    ]
    head = [Head(name, number=True) for name in ("Low", "25%", "Median", "75%", "High")]
    return Grid(title, [Head(item.x), *head], lines, note)


def chosen(places: Sequence[Any], axis: str) -> tuple[Sequence[Any], str]:
    """The places that there is room for: the newest times, or else the first ones."""
    if len(places) <= MOST:
        return places, ""
    if axis == "time":
        return places[-MOST:], f"The last {MOST} of {len(places)}"
    return places[:MOST], f"The first {MOST} of {len(places)}"


def shown(value: float | None) -> str:
    return NOTHING if value is None else figure(value)


def label(place: Any, answer: ChartAnswer) -> str:
    return place_label(place, answer.axis, answer.step, answer.every)


def row_label(point: Point, answer: ChartAnswer) -> str:
    down = answer.row_axis
    return place_label(point.row, down.axis, down.step, down.every) if down else ""


def measured(drawing: Drawing) -> str:
    if drawing.kind == "histogram" or drawing.measure == "count":
        return MEASURES["count"]
    return f"{MEASURES[drawing.measure]} of {drawing.y}"


def title_of(drawing: Drawing, every: str = "") -> str:
    """The chart in words, for one without a title. The Studio has the same words in `specTitle`."""
    each = f"{every} of {drawing.x}" if every else drawing.x
    by = f", by {drawing.color}" if drawing.color and drawing.kind != "box" else ""
    match drawing.kind:
        case "scatter":
            return f"{drawing.y} against {drawing.x}{by}"
        case "box":
            return f"Spread of {drawing.y} for each {each}"
        case "histogram":
            return f"Distribution of {drawing.x}{by}"
        case "figure":
            return measured(drawing)
        case "heatmap":
            return f"{measured(drawing)} for each {each} and {drawing.row}"
        case _:
            value = measured(drawing)
            return f"{f'Share of the {value.lower()}' if drawing.share else value} for each {each}{by}"
