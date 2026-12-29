//! Sends e-mails through the mail server of the installation.

use laravel::mail::{Address, Email, SentMessage, Transport};
use laravel::queue::Refused;
use lettre::message::{Mailbox, MultiPart, SinglePart};
use lettre::transport::smtp::authentication::Credentials;
use lettre::transport::smtp::client::{Tls, TlsParameters};
use lettre::{AsyncSmtpTransport, AsyncTransport, Message, Tokio1Executor};

use crate::config::SmtpServer;

/// What `MAIL_MAILER` calls it.
pub const SMTP: &str = "smtp";

/// The port on which a connection is encrypted from its first byte.
const ENCRYPTED: u16 = 465;

pub struct Smtp(AsyncSmtpTransport<Tokio1Executor>);

impl Smtp {
    /// A password never goes over a connection without encryption. A relay in the own network, which wants none, may
    /// have no encryption either.
    pub fn new(server: &SmtpServer) -> laravel::Result<Self> {
        let encryption = TlsParameters::new(server.host.clone())?;
        let tls = match (server.port, &server.username) {
            (ENCRYPTED, _) => Tls::Wrapper(encryption),
            (_, Some(_)) => Tls::Required(encryption),
            (_, None) => Tls::Opportunistic(encryption),
        };
        let mut transport = AsyncSmtpTransport::<Tokio1Executor>::builder_dangerous(&server.host)
            .port(server.port)
            .tls(tls);

        if let Some(username) = &server.username {
            transport = transport.credentials(Credentials::new(username.clone(), server.password.clone()));
        }

        Ok(Self(transport.build()))
    }
}

impl Transport for Smtp {
    async fn send(&self, email: &Email) -> laravel::Result<SentMessage> {
        match self.0.send(message(email)?).await {
            Ok(_) => Ok(SentMessage::new(email.id())),
            Err(error) if error.is_permanent() => Err(Refused::new(error.to_string()).into()),
            Err(error) => Err(error.into()),
        }
    }
}

fn message(email: &Email) -> laravel::Result<Message> {
    let mut message = Message::builder().from(mailbox(email.from())?).subject(email.subject());

    for address in email.to() {
        message = message.to(mailbox(address)?);
    }

    for address in email.cc() {
        message = message.cc(mailbox(address)?);
    }

    for address in email.bcc() {
        message = message.bcc(mailbox(address)?);
    }

    for address in email.reply_to() {
        message = message.reply_to(mailbox(address)?);
    }

    let text = email.text().unwrap_or_default().to_owned();

    Ok(match email.html() {
        Some(html) => message.multipart(MultiPart::alternative_plain_html(text, html.to_owned()))?,
        None => message.singlepart(SinglePart::plain(text))?,
    })
}

fn mailbox(address: &Address) -> laravel::Result<Mailbox> {
    Ok(Mailbox::new(
        address.name().map(ToOwned::to_owned),
        address.email().parse()?,
    ))
}
