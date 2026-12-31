"""Passes connections on. A jail has a network of its own, so what is inside meets the outside at a relay."""

import socket
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from functools import cache

UNIX = "unix:"


def pipe(source: socket.socket, target: socket.socket) -> None:
    try:
        while part := source.recv(65536):
            target.sendall(part)
        target.shutdown(socket.SHUT_WR)
    except OSError:
        source.close()
        target.close()


def relay(listener: socket.socket, connect: Callable[[], socket.socket]) -> None:
    """Connect whoever comes with somebody else, until the listener is closed."""

    def serve(near: socket.socket) -> None:
        with near:
            try:
                far = connect()
            except OSError:
                return
            with far:
                back = threading.Thread(target=pipe, args=(near, far), daemon=True)
                back.start()
                pipe(far, near)
                back.join()

    while True:
        try:
            near, _ = listener.accept()
        except OSError:
            return
        threading.Thread(target=serve, args=(near,), daemon=True).start()


@cache
def socket_file_open(address: str) -> str:
    """The address on this machine that leads to `unix:FILE:PATH`, because the client of MLflow only speaks to those.

    There is one for each file, as long as the process lives.
    """
    _, file, path = address.split(":", 2)

    def connect() -> socket.socket:
        far = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        far.connect(file)
        return far

    listener = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=relay, args=(listener, connect), daemon=True).start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}{path}"


@contextmanager
def port_open(inside: int) -> Generator[int]:
    """A port that others reach, and that leads to one that only this machine does."""
    with socket.create_server(("", 0)) as listener:

        def connect() -> socket.socket:
            far = socket.create_connection(("127.0.0.1", inside), 10)
            far.settimeout(None)
            return far

        threading.Thread(target=relay, args=(listener, connect), daemon=True).start()
        try:
            yield listener.getsockname()[1]
        finally:
            # Closing alone does not wake up whoever waits for the next connection.
            listener.shutdown(socket.SHUT_RDWR)
