"""The sign-in to an SSH server, for files that are on it and for databases that are behind it."""

from dataclasses import dataclass, field
from io import StringIO
from typing import Any

from datenstrecke.core.exceptions import DefinitionError


@dataclass(frozen=True)
class SshServer:
    host: str
    port: int
    user: str
    host_key: str
    """The key that it has to show, or its fingerprint, or the lines that `ssh-keyscan` prints."""
    password: str = field(default="", repr=False)
    private_key: str = field(default="", repr=False)
    passphrase: str = field(default="", repr=False)

    def options(self) -> dict[str, Any]:
        """The sign-in as arguments of paramiko. Without credentials, the ones of the machine are tried."""
        own = bool(self.password or self.private_key)
        return {
            "port": self.port,
            "username": self.user,
            "password": self.password or None,
            "pkey": self.key() if self.private_key else None,
            "allow_agent": not own,
            "look_for_keys": not own,
            "timeout": 10,
            "banner_timeout": 10,
            "auth_timeout": 20,
        }

    def key(self) -> Any:
        """The private key, whatever kind it is of."""
        from paramiko import ECDSAKey, Ed25519Key, PasswordRequiredException, RSAKey, SSHException

        for kind in (Ed25519Key, ECDSAKey, RSAKey):
            try:
                return kind.from_private_key(StringIO(self.private_key), self.passphrase or None)
            except PasswordRequiredException:
                raise DefinitionError("The private key needs its passphrase", field="connection") from None
            except (SSHException, ValueError):
                continue
        raise DefinitionError("The private key or its passphrase is wrong", field="connection")

    def policy(self) -> Any:
        """Accepts the server only when it shows the key that the connection states."""
        from paramiko import MissingHostKeyPolicy

        host, stated = self.host, self.host_key.split()

        class Stated(MissingHostKeyPolicy):
            def missing_host_key(self, client: Any, hostname: str, key: Any) -> None:
                if key.fingerprint in stated or key.get_base64() in stated:
                    return
                advice = (
                    "This is not the one in the connection. Ask its operator before you change it"
                    if stated
                    else "Compare it with the one that its operator gives you, and enter it as the host key"
                )
                raise DefinitionError(
                    f"{host} shows the host key {key.fingerprint} ({key.get_name()}). {advice}", field="connection"
                )

        return Stated()
