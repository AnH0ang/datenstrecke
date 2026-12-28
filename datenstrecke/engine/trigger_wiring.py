"""What a trigger names has to exist: datasets, and other triggers."""

from collections.abc import Iterator

from datenstrecke.engine.diagnostic import Diagnostic
from datenstrecke.engine.errors import suggest
from datenstrecke.engine.project import Project


def triggers_check(project: Project) -> Iterator[Diagnostic]:
    triggers = project.manifest.triggers if project.manifest else {}
    for key, trigger in triggers.items():
        for index, target in enumerate(trigger.build):
            if target not in project.needs:
                message = f"No dataset {target}{suggest(target, project.datasets)}"
                yield project.diagnostic_manifest(("triggers", key, "build", index), message)
        for index, name in enumerate(trigger.watch.datasets if trigger.watch else []):
            at = ("triggers", key, "watch", "datasets", index)
            if name not in project.datasets:
                yield project.diagnostic_manifest(at, f"No dataset {name}{suggest(name, project.datasets)}")
            elif name in project.origins:
                message = f"{project.origins[name][0]} writes {name}. A trigger watches what the project reads"
                yield project.diagnostic_manifest(at, message)
            elif not project.datasets[name].external:
                message = f"{name} is part of the project, so only publishing changes it. Watch an external dataset"
                yield project.diagnostic_manifest(at, message)
        if trigger.after and trigger.after not in triggers:
            message = f"No trigger {trigger.after}{suggest(trigger.after, triggers)}"
            yield project.diagnostic_manifest(("triggers", key, "after"), message)
    reported: set[str] = set()
    for key in triggers:
        chain = [key]
        while (before := triggers[chain[-1]].after) in triggers and before not in chain:
            chain.append(before)
        if before == key and key not in reported:
            reported.update(chain)
            message = f"These triggers wait for each other: {' → '.join([*chain, key][::-1])}"
            yield project.diagnostic_manifest(("triggers", key, "after"), message, code="cycle")
