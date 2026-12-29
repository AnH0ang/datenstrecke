use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::Mutex;
use std::thread;

use laravel::mail::{self, Message};
use laravel::testing::prelude::*;

/// What the mail server of the test was told.
static HEARD: Mutex<Vec<String>> = Mutex::new(Vec::new());

fn with_a_mail_server() -> Application {
    let server = TcpListener::bind("127.0.0.1:0").expect("a port is free");
    let port = server.local_addr().expect("it listens").port();
    thread::spawn(move || {
        for client in server.incoming().flatten() {
            thread::spawn(move || serve(client));
        }
    });

    app::testing::configure()
        .with_envs([("MAIL_MAILER", "smtp"), ("MAIL_HOST", "127.0.0.1")])
        .with_env("MAIL_PORT", port.to_string())
        .create()
}

/// As much of a mail server as one message needs. It knows nobody at `nowhere.example.com`.
fn serve(client: TcpStream) {
    let mut answers = client.try_clone().expect("a connection can be cloned");
    let mut answer = |text: &str| write!(answers, "{text}\r\n").expect("the client is there");
    let mut writes = false;
    answer("220 ready");

    for line in BufReader::new(client).lines().map_while(Result::ok) {
        HEARD.lock().unwrap().push(line.clone());

        match line.split([' ', ':']).next().unwrap_or_default() {
            "." => {
                writes = false;
                answer("250 taken");
            }
            _ if writes => {}
            "DATA" => {
                writes = true;
                answer("354 go on");
            }
            "RCPT" if line.contains("nowhere") => answer("550 nobody here"),
            "QUIT" => return answer("221 bye"),
            _ => answer("250 fine"),
        }
    }
}

#[laravel::test(app = with_a_mail_server)]
async fn a_message_goes_through_the_mail_server(_app: Application) -> laravel::Result<()> {
    let message = || Message::new().subject("Run failed").text("Look at the step features");
    mail::to("pat@example.com").send(message()).await?;

    let heard = HEARD.lock().unwrap().join("\n");
    assert!(heard.contains("RCPT TO:<pat@example.com>"), "{heard}");
    assert!(heard.contains("Subject: Run failed"), "{heard}");
    assert!(heard.contains("Look at the step features"), "{heard}");

    let refused = mail::to("pat@nowhere.example.com").send(message()).await;
    assert!(refused.unwrap_err().to_string().contains("nobody here"));

    Ok(())
}
