from collections.abc import Mapping


def clusters_name(number: int, names: Mapping[int, str]) -> list[str]:
    """What each cluster is called in the column `prediction`: its name, or its number."""
    return [names.get(place, f"Cluster {place}") for place in range(1, number + 1)]
