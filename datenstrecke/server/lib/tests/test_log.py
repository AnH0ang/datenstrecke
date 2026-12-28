"""What the server writes. Each test starts a process, because logging is set up once."""

import json
import os
import subprocess
import sys

SCRIPT = """
import logging
import sys
import structlog
from datenstrecke.server.lib.log import logging_setup

logging_setup(debug=sys.argv[1] == "true")
structlog.get_logger("datenstrecke.test").info("worker started", pool="default")
structlog.get_logger("datenstrecke.test").debug("too much detail")
logging.getLogger("_granian").error("Failed: %s", "/x", extra={"status_code": 500, "request": object()})


def connect(password):
    raise OSError("no route")


try:
    connect("hunter" + "2")
except OSError:
    structlog.get_logger("datenstrecke.test").exception("connection failed")
"""


def lines_logged(debug: str) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT, debug], env={**os.environ}, capture_output=True, text=True, check=True
    )
    assert "hunter2" not in done.stderr
    return done.stderr.splitlines()


def test_production_writes_one_json_object_per_line() -> None:
    started, failed, broken = map(json.loads, lines_logged("false"))
    assert started.pop("timestamp").endswith("Z")
    assert started == {"event": "worker started", "pool": "default", "level": "info", "logger": "datenstrecke.test"}
    del failed["timestamp"]
    assert failed == {"event": "Failed: /x", "status_code": 500, "level": "error", "logger": "_granian"}
    assert "OSError: no route" in broken["exception"]


def test_development_writes_text() -> None:
    lines = lines_logged("true")
    assert "worker started" in lines[0]
    assert sum("Failed: /x" in line for line in lines) == 1
    assert lines[-1] == "OSError: no route"
