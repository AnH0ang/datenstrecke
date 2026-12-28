from pathlib import PurePosixPath

from datenstrecke.engine.store import Store
from datenstrecke.server.settings import settings_get


def store_open(slug: str) -> Store:
    return Store(settings_get().server.store, slug)


def preview_path(store: Store, name: str) -> str:
    return f"{store.root}/.server/previews/{name}.arrow"


def log_folder(store: Store, run: str, node: str) -> str:
    return f"{store.root}/.server/logs/{run}/{node}"


def log_write(store: Store, run: str, node: str, number: int, text: str) -> None:
    store.write(f"{log_folder(store, run, node)}/{number:08d}.log", text.encode())


def log_read(store: Store, run: str, node: str, after: int) -> tuple[str, int]:
    """The text after a cursor, and the new cursor."""
    paths = store.files.glob(f"{log_folder(store, run, node)}/*.log")
    parts = {number: path for path in paths if (number := int(PurePosixPath(path).stem)) > after}
    text = b"".join(store.files.cat_file(parts[number]) for number in sorted(parts))
    return text.decode(errors="replace"), max(parts, default=after)
