from typing import override

from datenstrecke.engine.templates.base import REPOSITORY, BaseTemplate


class Empty(BaseTemplate):
    """A manifest and the Python environment of the churn example."""

    example = "churn"

    @override
    def files(self, name: str, source: str = str(REPOSITORY)) -> dict[str, str]:
        files = super().files(name, source)
        kept = {path: files[path] for path in ("pyproject.toml", "uv.lock", ".gitignore")}
        return {**kept, "datenstrecke.yaml": f'version: 2\nproject: {name}\ndescription: ""\n'}
