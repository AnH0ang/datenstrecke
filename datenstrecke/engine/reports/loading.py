"""Files to reports."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Literal

from pydantic import ValidationError

from datenstrecke.engine.diagnostic import Diagnostic
from datenstrecke.engine.documents import DocumentError, document_read, place, plain
from datenstrecke.engine.errors import suggest
from datenstrecke.engine.loading import message_of
from datenstrecke.engine.project import Project
from datenstrecke.engine.reports.items.base_data import BaseDataItem
from datenstrecke.engine.reports.report import Report


def report_files(files: Iterable[str]) -> list[str]:
    return sorted(path for path in files if re.fullmatch(r"reports/[^/]+\.ya?ml", path))


@dataclass
class ReportFile:
    file: str
    report: Report | None = None
    """None for one with an error in it."""
    document: Any = None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def name(self) -> str:
        """What the report is called in an address."""
        return PurePosixPath(self.file).stem

    def diagnostic(
        self, message: str, *path: Any, code: str = "invalid", severity: Literal["error", "warning"] = "error"
    ) -> Diagnostic:
        line, shown = place(self.document, path)
        return Diagnostic(message=message, file=self.file, field=shown, line=line, code=code, severity=severity)


def reports_load(project: Project) -> dict[str, ReportFile]:
    """Every report by its name. What is wrong with one is in its diagnostics."""
    found: dict[str, ReportFile] = {}
    for file in report_files(project.files):
        loaded = ReportFile(file)
        try:
            loaded.document = document_read(project.files[file])
            loaded.report = Report.model_validate(plain(loaded.document))
        except DocumentError as error:
            loaded.diagnostics.append(Diagnostic(message=error.message, file=file, line=error.line, code="syntax"))
        except ValidationError as error:
            loaded.diagnostics += [
                loaded.diagnostic(message_of(item), *item["loc"], code=item["type"]) for item in error.errors()
            ]
        else:
            loaded.diagnostics += report_problems(loaded, loaded.report, project)
        found[loaded.name] = loaded
    return found


def report_problems(loaded: ReportFile, report: Report, project: Project) -> Iterator[Diagnostic]:
    """What can be told without the columns of the datasets."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", loaded.name):
        message = f"{loaded.name} is not a valid name. Use lower-case letters, digits, - and _"
        yield Diagnostic(message=message, file=loaded.file)
    for index, item in enumerate(report.items):
        for name, message in item.problems():
            yield loaded.diagnostic(message, "items", index, name)
        # A dataset with an error in its entry has a message of its own.
        if not isinstance(item, BaseDataItem) or not item.dataset or item.dataset in project.entries:
            continue
        kind = project.kinds.get(item.dataset)
        if kind is None:
            message = f"No dataset {item.dataset}{suggest(item.dataset, project.datasets)}"
            yield loaded.diagnostic(message, "items", index, "dataset")
        elif kind != "table":
            message = f"{item.dataset} is of the kind {kind} and has no rows to show"
            yield loaded.diagnostic(message, "items", index, "dataset")
