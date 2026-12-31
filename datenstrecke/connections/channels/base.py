from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar

import httpx

from datenstrecke.integrations.outgoing import address_check, proxy_get


@dataclass(frozen=True)
class Message:
    title: str
    text: str
    link: str = ""
    """Where a person sees more. Empty when the installation does not know its address."""
    html: str = ""
    """The same as a page, with its link, for an e-mail. Empty when the text says everything."""
    event: dict[str, Any] = field(default_factory=dict)
    """The same for a program."""


class BaseChannelKind(ABC):
    """How a message gets to one kind of channel."""

    registry: ClassVar[dict[str, "BaseChannelKind"]] = {}
    name: ClassVar[str]
    """As in `Channel.Kind`."""

    def __init_subclass__(cls) -> None:
        if hasattr(cls, "name"):
            cls.registry[cls.name] = cls()

    @abstractmethod
    def send(self, *, target: str, url: str, message: Message) -> None:
        """An `OSError` or an error of httpx says why it did not arrive. The address may not be in it."""


class BaseWebhookKind(BaseChannelKind, ABC):
    """A channel that takes a POST request with JSON."""

    @abstractmethod
    def body(self, message: Message) -> dict[str, Any]: ...

    def send(self, *, target: str, url: str, message: Message) -> None:
        address_check(url)
        response = httpx.post(url, json=self.body(message), timeout=10, follow_redirects=True, proxy=proxy_get())
        if response.is_error:
            # `raise_for_status` would put the address into the message, and the address is a secret.
            raise OSError(f"The channel answered {response.status_code} {response.reason_phrase}")
