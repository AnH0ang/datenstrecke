import asyncio
import threading

from datenstrecke.assistant.relay import Relay


def test_work_runs_in_the_thread_that_reads():
    relay, here = Relay(), threading.current_thread()

    def looping() -> bool:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return False
        return True

    async def pieces():
        yield "a"
        yield str(await relay.outside(lambda: (threading.current_thread() is here, looping())))

    assert list(relay.read(pieces())) == ["a", "(True, False)"]


def test_a_reader_that_goes_away_stops_the_rest():
    stopped = []

    async def pieces():
        try:
            yield "a"
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            stopped.append(True)
            raise

    reading = Relay().read(pieces())
    assert next(reading) == "a"
    reading.close()
    assert stopped == [True]
