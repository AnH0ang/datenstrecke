from django.core.mail import mailers, send_mail

from datenstrecke.connections.channels.base import BaseChannelKind, Message


class Email(BaseChannelKind):
    name = "email"

    def send(self, *, target: str, url: str, message: Message) -> None:
        if "default" not in mailers:
            raise OSError("No mail server is set up. An administrator can set MAIL_PROVIDER or SMTP_HOST")
        text = f"{message.text}\n\n{message.link}" if message.link else message.text
        send_mail(message.title, text, None, [target], html_message=message.html or None)
