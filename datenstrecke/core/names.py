import re
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
"""What a dataset, a transform, a port or a parameter may be called."""


def project_names_check(names: bool | list[str]) -> bool | list[str]:
    for name in names if isinstance(names, list) else []:
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
            raise ValueError(f"{name} is not the name of a project. It has lower-case letters, digits, - and _")
    return names


def foreign_name_check(name: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_-]*/[a-z][a-z0-9_]*", name):
        raise ValueError(f"{name} is not a dataset of another project. Write PROJECT/DATASET, such as sales/orders")
    return name


ProjectNames = Annotated[bool | list[str], AfterValidator(project_names_check)]
"""Projects by their names, or true for every one."""
ForeignName = Annotated[str, AfterValidator(foreign_name_check)]
"""A dataset of another project."""
