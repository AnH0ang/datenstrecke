from functools import partial

from litestar import post as created

post = partial(created, status_code=200)
"""An operation that changes something. It answers with 200, as all of them do, and not with 201."""
