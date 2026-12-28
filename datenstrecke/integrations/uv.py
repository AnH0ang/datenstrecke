"""What uv says when it fails, in plain words."""

import re

PROBLEMS = {
    r"Because (?P<name>\S+) was not found in the (?:package registry|provided package locations)": (
        "The package index has no package {name}"
    ),
    r"Because there (?:is|are) no versions? of (?P<name>[\w.-]+)(?:\[.*?\])?==(?P<version>\S+)": (
        "{name} has no version {version}"
    ),
    r"Because only (?P<name>[\w.-]+)(?:\[.*?\])?<=(?P<newest>\S+) is available": (
        "{name} has no version that is new enough. The newest one is {newest}"
    ),
    r"does not satisfy Python(?P<python>[<>=!~][\w.,<>=!~*]*)": (
        "The package needs Python {python}, and `requires-python` of the project allows other versions as well"
    ),
    r"does not have an extra named [`'\"]?(?P<extra>[\w.-]+)": "The package has no extra {extra}",
    r"doesn't have a source distribution or wheel for the current platform": (
        "The package has no file for the system of the workers"
    ),
    r"Failed to build [`'\"]?(?P<name>[\w.@=-]+)": (
        "{name} has to be built from its source code on the worker, and that failed"
    ),
    r"No space left on device": "The disk of the worker is full",
    r"Network connectivity is disabled|error sending request|dns error|Failed to fetch": (
        "The package index cannot be reached from the worker"
    ),
    r" (?!project )(?P<package>[\w.-]\S*) depends? on (?P<need>[^ ,]+)": (
        "This does not fit the other packages of the project: {package} needs {need}"
    ),
    r"requirements are unsatisfiable": "This does not fit the other packages of the project",
}
"""What uv prints, and what that means for somebody who does not know uv. The first one that is found counts."""


def problem_of(output: str) -> str:
    """The reason of a failure in one sentence. Without a known one, it is the last cause that uv names."""
    text = re.sub(r"\s+", " ", output)
    for pattern, sentence in PROBLEMS.items():
        if found := re.search(pattern, text):
            return sentence.format(**{name: value.rstrip(".,`'\"") for name, value in found.groupdict().items()})
    causes = re.findall(r"^\s*(?:error|cause): (.+)$", output, re.MULTILINE)
    return causes[-1] if causes else (output.strip().rsplit("\n", 1)[-1] or "uv ended without a message")
