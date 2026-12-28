"""Query parameters that many operations take."""

from typing import Annotated

from litestar.params import Parameter

Environment = Annotated[str, Parameter(description="Environment name")]
Ref = Annotated[str, Parameter(description="Branch or commit")]
