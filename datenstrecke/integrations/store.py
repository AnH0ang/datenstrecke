from django.conf import settings

from datenstrecke.engine.store import Store

HIDDEN = ".server"


def store_open(slug: str) -> Store:
    return Store(settings.DATENSTRECKE_STORE, slug)


def log_folder(store: Store, run: str, node: str) -> str:
    return f"{store.base.rstrip('/')}/{store.project}/{HIDDEN}/logs/{run}/{node}"


def preview_path(store: Store, name: str) -> str:
    return f"{store.base.rstrip('/')}/{store.project}/{HIDDEN}/previews/{name}.arrow"


def log_write(store: Store, run: str, node: str, number: int, text: str) -> None:
    folder = log_folder(store, run, node)
    store.files.makedirs(folder, exist_ok=True)
    with store.files.open(f"{folder}/{number:08d}.log", "wb") as file:
        file.write(text.encode())


def log_read(store: Store, run: str, node: str, after: int) -> tuple[str, int]:
    """The text after a cursor, and the new cursor."""
    folder = log_folder(store, run, node)
    if not store.files.exists(folder):
        return "", after
    names = sorted(path.rsplit("/", 1)[-1] for path in store.files.ls(folder, detail=False))
    numbers = [int(name.removesuffix(".log")) for name in names if name.endswith(".log")]
    text = []
    for number in [number for number in numbers if number > after]:
        with store.files.open(f"{folder}/{number:08d}.log", "rb") as file:
            text.append(file.read().decode(errors="replace"))
        after = number
    return "".join(text), after
