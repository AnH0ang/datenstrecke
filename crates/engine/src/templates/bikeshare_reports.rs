//! What citizens report about bikes that stand in the way or are broken, as three different forms send it.

use std::path::Path;

use jiff::ToSpan;
use jiff::civil::DateTime;
use polars::prelude::*;
use serde_json::json;

use super::bikeshare_data::{BIKES, Station};
use super::chance::Chance;
use super::writing::file_create;
use crate::Refusal;

/// Latitude and longitude.
pub const CENTRE: (f64, f64) = (50.05, 8.65);
const NAMES: [&str; 6] = [
    "anna  MÜLLER",
    "Jonas Weber ",
    " Léa Dubois",
    "omar haddad",
    "Mia  Schulz",
    "Tim O'Neil",
];
const TROUBLES: [&str; 5] = [
    "brake does not work",
    "chain is off",
    "tyre is flat",
    "stands on the pavement",
    "lies in the river",
];

/// One form as it was sent.
#[derive(Clone)]
struct Report {
    number: i64,
    received: String,
    channel: &'static str,
    reporter: &'static str,
    email: String,
    phone: String,
    place: String,
    latitude: f64,
    longitude: f64,
    message: String,
    waited: i64,
    answer: Option<i64>,
    speed: Option<i64>,
    details: String,
}

/// Names are written by hand, dates come in two formats, and a report is sometimes sent twice.
pub fn write(folder: &Path, stations: &[Station], last: DateTime) -> Result<(), Refusal> {
    let mut chance = Chance::new(23);
    let mut reports = Vec::new();

    for number in 1..=400 {
        let report = drawn(&mut chance, stations, last, number);

        if number % 25 == 0 {
            reports.push(report.clone());
        }

        reports.push(report);
    }

    let all = |of: fn(&Report) -> &str| reports.iter().map(of).collect::<Vec<_>>();
    let mut frame = df!(
        "report_id" => reports.iter().map(|report| report.number).collect::<Vec<_>>(),
        "received" => all(|report| &report.received),
        "channel" => all(|report| report.channel),
        "reporter" => all(|report| report.reporter),
        "email" => all(|report| &report.email),
        "phone" => all(|report| &report.phone),
        "place" => all(|report| &report.place),
        "latitude" => reports.iter().map(|report| report.latitude).collect::<Vec<_>>(),
        "longitude" => reports.iter().map(|report| report.longitude).collect::<Vec<_>>(),
        "message" => all(|report| &report.message),
        "waited_minutes" => reports.iter().map(|report| report.waited).collect::<Vec<_>>(),
        "rating_answer" => reports.iter().map(|report| report.answer).collect::<Vec<_>>(),
        "rating_speed" => reports.iter().map(|report| report.speed).collect::<Vec<_>>(),
        "details" => all(|report| &report.details),
    )?;
    CsvWriter::new(file_create(&folder.join("reports.csv"))?).finish(&mut frame)?;

    zones_write(folder)
}

fn drawn(chance: &mut Chance, stations: &[Station], last: DateTime, number: i64) -> Report {
    let station = &stations[chance.between(0, stations.len() as i64) as usize];
    let received = last - chance.between(0, 60 * 24 * 120).minutes();
    let reporter = chance.any(&NAMES);
    let bike = if chance.next() < 0.97 {
        chance.between(1, BIKES + 1)
    } else {
        9_000 + number
    };
    let mut details = json!({ "app": { "version": format!("4.{}", chance.between(0, 6)) } });

    if chance.next() < 0.8 {
        details["photos"] = chance.between(0, 4).into();
    }

    let rating = |chance: &mut Chance| (chance.next() < 0.7).then(|| chance.between(1, 6));

    Report {
        number,
        received: match number {
            // Some come without a date that can be read.
            number if number % 40 == 0 => "yesterday".to_owned(),
            number if number % 3 == 0 => received.strftime("%Y-%m-%dT%H:%M").to_string(),
            _ => received.strftime("%d.%m.%Y %H:%M").to_string(),
        },
        channel: chance.pick(&[("A", 0.5), ("W", 0.3), ("P", 0.2)]),
        reporter,
        email: format!("{}.{}@example.com", first_name(reporter), number % 60),
        phone: format!("+49 170 {}", chance.between(1_000_000, 9_999_999)),
        place: typed(chance, station.name),
        latitude: rounded(station.latitude + chance.normal(0.001)),
        longitude: rounded(station.longitude + chance.normal(0.001_5)),
        message: format!(
            "{} {bike}: {}{}",
            chance.any(&["Bike", "bike no.", "BIKE"]),
            chance.any(&TROUBLES),
            chance.any(&["", ", pls collect"])
        ),
        waited: if number % 50 == 0 {
            5_000
        } else {
            chance.gamma(2.0, 15.0) as i64
        },
        answer: rating(chance),
        speed: rating(chance),
        details: details.to_string(),
    }
}

/// Written as heard: a letter is missing, or everything is in capitals.
fn typed(chance: &mut Chance, name: &str) -> String {
    let (way, missing) = (chance.next(), chance.between(2, name.len() as i64 - 1) as usize);

    if way < 0.4 {
        name.chars()
            .enumerate()
            .filter(|(at, _)| *at != missing)
            .map(|(_, letter)| letter)
            .collect()
    } else if way < 0.5 {
        name.to_uppercase()
    } else {
        name.to_owned()
    }
}

fn first_name(reporter: &str) -> String {
    let first = reporter.split_whitespace().next().unwrap_or_default().to_lowercase();
    let mut letters = first.chars();

    letters
        .next()
        .map(|letter| letter.to_uppercase().chain(letters).collect())
        .unwrap_or_default()
}

fn rounded(degrees: f64) -> f64 {
    (degrees * 1_000_000.0).round() / 1_000_000.0
}

/// Areas in which no bike may stand. One is `GeoJSON` and one is WKT.
fn zones_write(folder: &Path) -> Result<(), Refusal> {
    let (north, east) = CENTRE;
    let square = [
        [east - 0.02, north],
        [east, north],
        [east, north + 0.01],
        [east - 0.02, north + 0.01],
        [east - 0.02, north],
    ];
    let shore = [
        [east - 0.03, north - 0.05],
        [east + 0.03, north - 0.05],
        [east, north - 0.03],
        [east - 0.03, north - 0.05],
    ];
    let outline: Vec<_> = shore.iter().map(|[x, y]| format!("{x} {y}")).collect();
    let mut zones = df!(
        "zone" => ["Old town", "Lake shore"],
        "shape" => [
            json!({ "type": "Polygon", "coordinates": [square] }).to_string(),
            format!("POLYGON (({}))", outline.join(", ")),
        ],
    )?;
    CsvWriter::new(file_create(&folder.join("zones.csv"))?).finish(&mut zones)?;

    Ok(())
}
