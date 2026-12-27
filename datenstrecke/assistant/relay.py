import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any


class Relay:
    """Lets a thread read an asynchronous stream, and do work for it in between.

    Django answers a request in a thread, and its database works only where no event loop runs. So the loop runs until
    there is a piece of the answer or work to do, and rests while the thread sends the one or does the other.
    """

    def __init__(self) -> None:
        self.waiting: asyncio.Queue[Any] = asyncio.Queue()

    async def outside[T](self, work: Callable[[], T]) -> T:
        """The result of something that has to run outside of the event loop."""
        done: asyncio.Future[T] = asyncio.get_running_loop().create_future()
        self.waiting.put_nowait((work, done))
        return await done

    def read(self, pieces: AsyncIterator[str]) -> Iterator[str]:
        """The pieces as they come. A reader that goes away cancels what is still running."""

        async def fill() -> None:
            try:
                async for piece in pieces:
                    self.waiting.put_nowait(piece)
            finally:
                self.waiting.put_nowait(None)

        with asyncio.Runner() as runner:
            # One task for the whole stream, because the libraries below bind what they open to their task.
            task = runner.get_loop().create_task(fill())
            while (item := runner.run(self.waiting.get())) is not None:
                if isinstance(item, str):
                    yield item
                    continue
                work, done = item
                try:
                    done.set_result(work())
                except Exception as error:
                    done.set_exception(error)
            runner.run(asyncio.wait([task]))
            task.result()
