"""The jail around the code of projects, made by nsjail. Without it, that code could read whatever its worker can: the
secrets of the server, and the files of every other project."""

import json
import platform
import subprocess
import tempfile
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import structlog
from django.conf import settings

from datenstrecke.integrations.networks import METADATA, metadata_needed, networks_closed, networks_reachable

logger = structlog.get_logger(__name__)

SYSTEM = [
    "/bin", "/lib", "/lib32", "/lib64", "/sbin", "/usr",
    "/etc/alternatives", "/etc/ca-certificates", "/etc/fonts", "/etc/group", "/etc/ld.so.cache", "/etc/localtime",
    "/etc/mime.types", "/etc/nsswitch.conf", "/etc/passwd", "/etc/ssl",
]  # fmt: skip
"""What every program needs. None of it is secret."""

DEVICES = ["/dev/full", "/dev/null", "/dev/random", "/dev/urandom", "/dev/zero"]

ADDRESS, GATEWAY, RESOLVER = "10.255.255.2", "10.255.255.1", "10.255.255.53"
"""The network inside of the jail. Nothing outside of it sees these addresses."""

START = """\
tries=0
until ip -4 route show default | grep -q "$GATEWAY"; do
  tries=$((tries + 1)); [ "$tries" -lt 200 ] || { echo "The jail has no network"; exit 1; }; sleep 0.02
done
for net in $CLOSED; do ip route replace unreachable "$net"; done
for net in $REACHABLE; do ip route replace "$net" via "$GATEWAY"; done
if [ -e /proc/net/if_inet6 ]; then ip -6 route add unreachable default metric 1; fi
unset CLOSED REACHABLE GATEWAY tries
exec setpriv --bounding-set=-all --inh-caps=-all --ambient-caps=-all -- "$@"
"""
"""Closes networks, gives up the right to open them again, and only then starts the program.

The network comes a moment after the jail, and what was closed before that would be in its way. IPv6 is closed as a
whole, because nsjail 3.6 cannot leave it out. It mixes up the two options of its helper for that.
"""

FORBIDDEN = [
    # Ways into another process, and into the kernel. Most kernel exploits of the last years went through one of these.
    "add_key", "bpf", "delete_module", "finit_module", "fsconfig", "fsmount", "fsopen", "fspick", "init_module",
    "kcmp", "kexec_load", "keyctl", "mount", "move_mount", "open_by_handle_at", "open_tree", "perf_event_open",
    "pivot_root", "process_vm_readv", "process_vm_writev", "ptrace", "request_key", "setns", "umount", "unshare",
    "userfaultfd",
]  # fmt: skip

SPECIAL_FILES = ["mknodat", "symlinkat"]
"""The server reads files that a project has written. A link would lead it to its own secrets, and it would wait at a
pipe for ever."""


@dataclass(frozen=True)
class Limits:
    """How much a process may take. Nothing means without a limit."""

    memory: int = 0
    """In bytes."""
    cpus: int = 0
    seconds: int = 0


@dataclass(frozen=True)
class Room:
    """Where a process of a project lives: the files that it sees, besides Python and the engine, and its limits."""

    read: tuple[Path, ...] = ()
    write: tuple[Path, ...] = ()
    limits: Limits = Limits()
    port: int = 0
    """Where it answers this machine from inside of the jail."""
    links: bool = False
    """Whether it may make symbolic links, which uv needs. Whoever reads what it wrote has to look out for them."""


def text_of(value: str) -> str:
    """A string in the text format of Protocol Buffers."""
    return json.dumps(value, ensure_ascii=False)


def mount(source: str | Path, *, write: bool = False, needed: bool = True, target: str | Path = "") -> str:
    flags = f"is_bind: true rw: {str(write).lower()} mandatory: {str(needed).lower()} nosuid: true"
    return f"mount {{ src: {text_of(str(source))} dst: {text_of(str(target or source))} {flags} }}"


def seccomp(*, links: bool) -> str:
    """The calls to the kernel that fail, in the language of Kafel."""
    names = [*FORBIDDEN, *([] if links else SPECIAL_FILES)]
    if platform.machine() == "x86_64":
        names += [] if links else ["mknod", "symlink"]
    new_user, crypto, virtual = 0x10000000, 38, 40
    return f"""\
POLICY jail {{
  ERRNO(1) {{ {", ".join(names)}, clone(flags) {{ (flags & {new_user}) != 0 }} }},
  ERRNO(38) {{ clone3, io_uring_enter, io_uring_register, io_uring_setup }},
  ERRNO(97) {{ socket(domain) {{ domain == {crypto} || domain == {virtual} }} }}
}}
USE jail DEFAULT ALLOW"""


def config_write(room: Room, folder: Path) -> str:
    """The settings of nsjail for one process, in the text format of its `config.proto`."""
    # What is written comes last, because it can be inside of a folder that is only read.
    mounts = [mount(path, needed=False) for path in SYSTEM]
    mounts += [mount(path, write=True) for path in DEVICES]
    mounts += [
        f'mount {{ src_content: "nameserver {RESOLVER}\\n" dst: "/etc/resolv.conf" }}',
        'mount { src_content: "127.0.0.1 localhost\\n" dst: "/etc/hosts" }',
        'mount { dst: "/tmp" fstype: "tmpfs" rw: true options: "size=256m" }',
        'mount { dst: "/dev/shm" fstype: "tmpfs" rw: true options: "size=256m" }',
    ]
    mounts += [mount(path) for path in room.read]
    mounts += [mount(path, write=True) for path in room.write]
    limits = [f"max_cpus: {room.limits.cpus}"] if room.limits.cpus else []
    return "\n".join(
        [
            "mode: ONCE",
            "log_level: ERROR",
            f"cwd: {text_of(str(folder))}",
            # Whoever starts it has given it a clean environment.
            "keep_env: true",
            "mount_proc: true",
            "clone_newcgroup: false",
            f"time_limit: {room.limits.seconds}",
            "rlimit_as_type: INF",
            "rlimit_cpu_type: INF",
            "rlimit_fsize_type: INF",
            "rlimit_nofile: 65536",
            # Threads count as well, and it is all jails together that may have this many.
            "rlimit_nproc: 8192",
            "rlimit_stack_type: SOFT",
            "rlimit_memlock_type: SOFT",
            *limits,
            'cap: "CAP_NET_ADMIN"',
            'cap: "CAP_SETPCAP"',
            'uidmap { inside_id: "1000" }',
            'gidmap { inside_id: "1000" }',
            "user_net {",
            f'  enable: true ip: "{ADDRESS}" gw: "{GATEWAY}" dns_forward: "{RESOLVER}"',
            "  no_map_gw: true enable_icmp: false",
            # Only this machine reaches it, because the jail could not answer to a network that it is closed to.
            f'  tcp_ports: "{f"127.0.0.1/{room.port}" if room.port else "none"}"',
            "}",
            f"seccomp_string: {text_of(seccomp(links=room.links))}",
            *mounts,
        ]
    )


@contextmanager
def jailed(
    command: list[str], *, folder: Path, environment: Mapping[str, str], room: Room
) -> Generator[tuple[list[str], dict[str, str]]]:
    """The command and the environment that start a program inside of a jail, for as long as it runs."""
    if not sandbox_active():
        yield command, {**environment}
        return
    reachable = [*networks_reachable(), *([METADATA] if metadata_needed() else [])]
    closed = [network for network in networks_closed() if network not in reachable]
    added = {
        "CLOSED": " ".join(str(network) for network in closed if network.version == 4),
        "REACHABLE": " ".join(str(network) for network in reachable if network.version == 4),
        "GATEWAY": GATEWAY,
    }
    with tempfile.NamedTemporaryFile("w", prefix="datenstrecke-jail-", suffix=".cfg") as file:
        file.write(config_write(room, folder))
        file.flush()
        yield (
            ["nsjail", "--config", file.name, "--", "/bin/sh", "-ec", START, "sh", *command],
            {**environment, **added},
        )


@cache
def sandbox_active() -> bool:
    """Whether the code of projects runs in a jail on this machine."""
    if settings.SANDBOX == "off":
        return False
    problem = sandbox_try()
    if not problem:
        return True
    if settings.SANDBOX == "on":
        raise RuntimeError(f"DATENSTRECKE_SANDBOX is on, and this machine can't start a jail: {problem}")
    logger.error("the code of projects runs without a jail", reason=problem)
    return False


def sandbox_try() -> str:
    """Start a jail that does nothing. Returns what went wrong."""
    with tempfile.NamedTemporaryFile("w", prefix="datenstrecke-jail-", suffix=".cfg") as file:
        file.write(config_write(Room(), Path("/")))
        file.flush()
        command = ["nsjail", "--config", file.name, "--", "/bin/sh", "-ec", START, "sh", "/bin/true"]
        environment = {
            "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "CLOSED": "10.0.0.0/8",
            "GATEWAY": GATEWAY,
        }
        try:
            ended = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            return str(error)
    return "" if ended.returncode == 0 else ended.stderr.strip()[-500:] or f"code {ended.returncode}"
