//! The demo data of the bikeshare example: a year and a half of a small bike share, as its systems export it.
//!
//! Demand follows the weather, the weekday and the station. Bikes break by their age, their model and their use.

use std::f64::consts::TAU;
use std::io::Write;
use std::path::Path;

use jiff::ToSpan;
use jiff::civil::{Date, Weekday};
use polars::prelude::*;
use rusqlite::{Connection, params};
use serde_json::json;

use super::chance::Chance;
use super::writing::{file_create, moments, parquet_write};
use super::{bikeshare_reports, unwritable};
use crate::Refusal;

const DAYS: usize = 540;
pub const BIKES: i64 = 300;
const DISTRICTS: [&str; 3] = ["centre", "north", "south"];
/// A fault, and how often a repair is about it.
const FAULTS: [(&str, f64); 4] = [("brake", 0.3), ("chain", 0.3), ("tyre", 0.25), ("light", 0.15)];
/// Eight for each district.
const STATIONS: [&str; 24] = [
    "Central Station",
    "Town Hall",
    "Market Square",
    "Opera",
    "Old Bridge",
    "Museum Island",
    "Law Courts",
    "Exchange",
    "University",
    "Science Park",
    "North Gate",
    "Tram Depot",
    "Hospital",
    "Brewery",
    "Canal Lock",
    "Trade Fair",
    "City Forest",
    "Lido",
    "Rose Garden",
    "Stadium",
    "Observatory",
    "Vineyard",
    "South Beach",
    "Ferry Pier",
];

pub struct Station {
    number: i64,
    pub name: &'static str,
    /// Its place in [`DISTRICTS`].
    district: usize,
    popular: f64,
    pub latitude: f64,
    pub longitude: f64,
}

struct Day {
    date: Date,
    holiday: bool,
    warmth: f64,
    /// Millimetres in the whole day.
    rain: f64,
}

struct Bike {
    number: i64,
    model: &'static str,
    /// In days.
    age: i64,
    /// How often people choose it, compared with the others.
    used: f64,
}

struct Trip {
    number: i64,
    bike: i64,
    from: i64,
    to: i64,
    /// Seconds after the first day began.
    second: i64,
    minutes: i64,
    casual: bool,
}

pub fn seed(folder: &Path, uploads: &Path, last: Date) -> Result<(), Refusal> {
    let lake = folder.join("lake");
    let mut chance = Chance::new(11);
    let first = last
        .checked_sub((DAYS as i64 - 1).days())
        .map_err(|error| unwritable(folder, error))?;
    let holidays = holidays(first.year()..=last.year() + 1);
    holidays_write(&holidays, uploads)?;

    let days: Vec<_> = first
        .series(1.day())
        .take(DAYS)
        .map(|date| day(&mut chance, date, &holidays))
        .collect();
    weather_write(&mut chance, first, &days, &lake.join("weather/hourly.arrow"))?;

    let stations = stations(&mut chance);
    let bikes = bikes(&mut chance);

    // The fleet lives in a database, one for prod and a copy for the branches.
    for environment in ["prod", "dev"] {
        let path = folder.join("fleet").join(format!("{environment}.db"));
        fleet_write(&path, first, &stations, &bikes)?;
    }

    bikeshare_reports::write(&lake, &stations, last.at(20, 0, 0, 0))?;

    let trips = trips(&mut chance, &days, &stations, &bikes);
    // Both systems have recorded one week.
    let switched = (DAYS as i64 * 2 / 5) * 86_400;
    let begins = trips.partition_point(|trip| trip.second < switched);
    let ends = trips.partition_point(|trip| trip.second < switched + 7 * 86_400);
    archive_write(first, &trips[..ends], &lake.join("archive/trips_final.csv"))?;
    trips_write(&mut chance, first, &trips[begins..], &lake.join("trips"))?;

    tickets_write(&mut chance, first, &bikes, &lake.join("tickets.ndjson"))
}

fn holidays(years: std::ops::RangeInclusive<i16>) -> Vec<(Date, &'static str)> {
    let of_year = [
        (1, 1, "New Year"),
        (5, 1, "Labour Day"),
        (10, 3, "Unity Day"),
        (12, 25, "Christmas"),
    ];

    years
        .flat_map(|year| of_year.map(|(month, day, name)| (Date::constant(year, month, day), name)))
        .collect()
}

fn holidays_write(holidays: &[(Date, &str)], uploads: &Path) -> Result<(), Refusal> {
    let rows: Vec<_> = holidays
        .iter()
        .map(|(day, name)| json!({ "day": day.to_string(), "name": name }))
        .collect();
    let path = uploads.join("holidays.json");

    serde_json::to_writer_pretty(file_create(&path)?, &rows).map_err(|error| unwritable(&path, error))
}

fn day(chance: &mut Chance, date: Date, holidays: &[(Date, &str)]) -> Day {
    let season = f64::from(date.day_of_year() - 20) / 365.0;

    Day {
        date,
        holiday: holidays.iter().any(|(holiday, _)| *holiday == date),
        warmth: 11.0 - 9.0 * (TAU * season).cos() + chance.normal(2.5),
        rain: if chance.next() < 0.3 {
            chance.gamma(1.4, 4.0)
        } else {
            0.0
        },
    }
}

impl Day {
    fn weekend(&self) -> bool {
        matches!(self.date.weekday(), Weekday::Saturday | Weekday::Sunday)
    }

    /// How much people want to ride.
    fn pull(&self) -> f64 {
        let warm = 0.3 + 0.045 * self.warmth.clamp(0.0, 25.0);

        warm * if self.rain > 3.0 { 0.6 } else { 1.0 } * if self.holiday { 0.5 } else { 1.0 }
    }
}

/// Every three hours, with a column for each district, and with gaps where a sensor was silent.
fn weather_write(chance: &mut Chance, first: Date, days: &[Day], path: &Path) -> Result<(), Refusal> {
    let hours: Vec<_> = days
        .iter()
        .enumerate()
        .flat_map(|(at, day)| (0..8).map(move |part| (at as i64 * 24 + part * 3, part * 3, day)))
        .collect();
    let seconds: Vec<_> = hours.iter().map(|(hour, _, _)| hour * 3_600).collect();
    let mut columns = vec![
        moments(first, &seconds)?.with_name("measured_at".into()).into_column(),
        Column::new(
            "rain_mm".into(),
            hours
                .iter()
                .map(|(_, _, day)| (day.rain / 8.0 * 100.0).round() / 100.0)
                .collect::<Vec<_>>(),
        ),
    ];

    for (district, warmer) in DISTRICTS.into_iter().zip([1.5, -0.5, 0.0]) {
        let measured = |(at, (_, hour, day)): (usize, &(i64, i64, &Day))| {
            let value = day.warmth + 4.0 * ((*hour as f64 - 9.0) / 24.0 * TAU).sin() + warmer + chance.normal(0.6);
            let silent = chance.next() < 0.02 && at > 0;

            (!silent).then(|| (value * 10.0).round() / 10.0)
        };
        let values: Vec<_> = hours.iter().enumerate().map(measured).collect();
        columns.push(Column::new(district.into(), values));
    }

    let mut weather = DataFrame::new(hours.len(), columns)?;
    IpcWriter::new(file_create(path)?).finish(&mut weather)?;

    Ok(())
}

fn stations(chance: &mut Chance) -> Vec<Station> {
    STATIONS
        .into_iter()
        .enumerate()
        .map(|(at, name)| {
            // Each district has two rows of four stations, some kilometres north or south of the centre.
            let (district, place) = (at / 8, at % 8);
            let north = [0.0, 0.035, -0.035][district] + if place < 4 { 0.004 } else { -0.004 };
            let east = 0.012 * ((place % 4) as f64 - 1.5);
            let (latitude, longitude) = bikeshare_reports::CENTRE;
            let rounded = |degrees: f64| (degrees * 100_000.0).round() / 100_000.0;

            Station {
                number: 100 + at as i64,
                name,
                district,
                popular: chance.gamma(3.0, 1.0) + 0.8,
                latitude: rounded(latitude + north),
                longitude: rounded(longitude + east),
            }
        })
        .collect()
}

fn bikes(chance: &mut Chance) -> Vec<Bike> {
    (1..=BIKES)
        .map(|number| Bike {
            number,
            model: chance.pick(&[("city", 0.6), ("electric", 0.3), ("cargo", 0.1)]),
            age: chance.between(30, 1_500),
            used: chance.gamma(2.0, 1.0) + 0.3,
        })
        .collect()
}

fn fleet_write(path: &Path, first: Date, stations: &[Station], bikes: &[Bike]) -> Result<(), Refusal> {
    // An empty file is an empty database.
    file_create(path)?;
    let written = || {
        let mut connection = Connection::open(path)?;
        let transaction = connection.transaction()?;
        transaction.execute_batch(
            "CREATE TABLE stations (
                station_id INTEGER, name TEXT, district TEXT, docks INTEGER, latitude REAL, longitude REAL
            );
            CREATE TABLE bikes (bike_id INTEGER, model TEXT, in_service_since TEXT, retired INTEGER);",
        )?;

        for station in stations {
            transaction.execute(
                "INSERT INTO stations VALUES (?, ?, ?, ?, ?, ?)",
                params![
                    station.number,
                    station.name,
                    DISTRICTS[station.district],
                    10 + (4.0 * station.popular) as i64,
                    station.latitude,
                    station.longitude,
                ],
            )?;
        }

        for bike in bikes {
            let since = first.saturating_sub(bike.age.days()).to_string();
            let retired = bike.number % 25 == 0;
            transaction.execute(
                "INSERT INTO bikes VALUES (?, ?, ?, ?)",
                params![bike.number, bike.model, since, i64::from(retired)],
            )?;
        }

        transaction.commit()
    };

    written().map_err(|error| unwritable(path, error))
}

/// The trips in the order of their start. People commute in the centre, and go to the lake on weekends.
fn trips(chance: &mut Chance, days: &[Day], stations: &[Station], bikes: &[Bike]) -> Vec<Trip> {
    let targets: Vec<_> = stations
        .iter()
        .map(|station| (station.number, station.popular))
        .collect();
    let fleet: Vec<_> = bikes.iter().map(|bike| (bike.number, bike.used)).collect();
    let mut trips = Vec::new();

    for station in stations {
        for (at, day) in days.iter().enumerate() {
            let weekday = if day.weekend() {
                [0.6, 0.7, 1.7][station.district]
            } else {
                1.0
            };

            for _ in 0..chance.count(1.5 * station.popular * weekday * day.pull()) {
                let busiest = chance.pick(&[(8.0, 0.3), (13.0, 0.3), (17.5, 0.4)]);
                let hour = (busiest + chance.normal(1.6)).clamp(0.0, 23.9);
                let casual = chance.next() < if day.weekend() { 0.5 } else { 0.2 };
                let ride = chance.gamma(2.2, 6.0) * if casual { 1.7 } else { 1.0 };

                trips.push(Trip {
                    number: 0,
                    bike: chance.pick(&fleet),
                    from: station.number,
                    to: chance.pick(&targets),
                    second: at as i64 * 86_400 + (hour * 3_600.0) as i64,
                    minutes: (4.0 + ride).clamp(2.0, 600.0) as i64,
                    casual,
                });
            }
        }
    }

    trips.sort_by_key(|trip| trip.second);

    for (number, trip) in (1..).zip(&mut trips) {
        trip.number = number;
    }

    trips
}

fn numbers(trips: &[&Trip], of: fn(&Trip) -> i64) -> Vec<i64> {
    trips.iter().map(|trip| of(trip)).collect()
}

/// The export of the system before: other names, another separator, and a duration in the place of an end.
fn archive_write(first: Date, trips: &[Trip], path: &Path) -> Result<(), Refusal> {
    let trips: Vec<_> = trips.iter().collect();
    let tariff = |trip: &&Trip| if trip.casual { "SINGLE" } else { "PASS" };
    let mut archive = df!(
        "TripNo" => numbers(&trips, |trip| trip.number),
        "Bike" => numbers(&trips, |trip| trip.bike),
        "From" => numbers(&trips, |trip| trip.from),
        "To" => numbers(&trips, |trip| trip.to),
        "Start" => moments(first, &numbers(&trips, |trip| trip.second))?,
        "Minutes" => numbers(&trips, |trip| trip.minutes),
        "Tariff" => trips.iter().map(tariff).collect::<Vec<_>>(),
    )?;
    CsvWriter::new(file_create(path)?)
        .with_separator(b';')
        .with_datetime_format(Some("%Y-%m-%d %H:%M:%S".into()))
        .finish(&mut archive)?;

    Ok(())
}

/// One file per month, with the mistakes of real data: clocks that go backwards, lost bikes and repeated rows.
fn trips_write(chance: &mut Chance, first: Date, trips: &[Trip], folder: &Path) -> Result<(), Refusal> {
    struct Sent<'a> {
        trip: &'a Trip,
        bike: Option<i64>,
        ended: i64,
    }

    let mut sent: Vec<(Date, Vec<Sent<'_>>)> = Vec::new();

    for trip in trips {
        let month = (first + (trip.second / 86_400).days()).first_of_month();

        if sent.last().is_none_or(|(known, _)| *known != month) {
            sent.push((month, Vec::new()));
        }

        let luck = chance.next();
        let times = if trip.number % 250 == 0 { 2 } else { 1 };
        let rides = (0..times).map(|_| Sent {
            trip,
            bike: (luck <= 0.997).then_some(trip.bike),
            ended: trip.second + trip.minutes * if luck < 0.004 { -60 } else { 60 },
        });

        if let Some((_, rows)) = sent.last_mut() {
            rows.extend(rides);
        }
    }

    for (month, rows) in &sent {
        let trips: Vec<_> = rows.iter().map(|row| row.trip).collect();
        let ended: Vec<_> = rows.iter().map(|row| row.ended).collect();
        let rider = |trip: &&Trip| if trip.casual { "casual" } else { "member" };
        let frame = df!(
            "trip_id" => numbers(&trips, |trip| trip.number),
            "bike_id" => rows.iter().map(|row| row.bike).collect::<Vec<_>>(),
            "from_station" => numbers(&trips, |trip| trip.from),
            "to_station" => numbers(&trips, |trip| trip.to),
            "started_at" => moments(first, &numbers(&trips, |trip| trip.second))?,
            "ended_at" => moments(first, &ended)?,
            "rider" => trips.iter().map(rider).collect::<Vec<_>>(),
        )?;
        parquet_write(frame, &folder.join(format!("{}.parquet", month.strftime("%Y-%m"))))?;
    }

    Ok(())
}

/// Repair tickets. Mechanics have not judged the newest ones yet.
fn tickets_write(chance: &mut Chance, first: Date, bikes: &[Bike], path: &Path) -> Result<(), Refusal> {
    let mean = bikes.iter().map(|bike| bike.used).sum::<f64>() / bikes.len() as f64;
    let variance = bikes.iter().map(|bike| (bike.used - mean).powi(2)).sum::<f64>() / bikes.len() as f64;
    let risk = |bike: &Bike| {
        let wear = 0.9 * (bike.used - mean) / variance.sqrt()
            + 0.5 * (bike.age as f64 / 365.0 - 2.0)
            + if bike.model == "cargo" { 0.7 } else { 0.0 };

        (0.003_5 * wear.exp()).clamp(0.0, 0.2)
    };
    let mut lines = Vec::new();
    let mut number = 0;

    for day in 0..DAYS {
        for bike in bikes {
            if chance.next() >= risk(bike) {
                continue;
            }

            number += 1;
            let ticket = ticket(chance, first, bike, number, day);

            // The form of the app sometimes sends a ticket twice.
            for _ in 0..if number % 40 == 0 { 2 } else { 1 } {
                lines.extend(ticket.to_string().into_bytes());
                lines.push(b'\n');
            }
        }
    }

    file_create(path)?
        .write_all(&lines)
        .map_err(|error| unwritable(path, error))
}

fn ticket(chance: &mut Chance, first: Date, bike: &Bike, number: i64, day: usize) -> serde_json::Value {
    let mut left = FAULTS.to_vec();
    let mut faults = Vec::new();

    for _ in 0..chance.pick(&[(1, 0.6), (2, 0.3), (3, 0.1)]) {
        let fault = chance.pick(&left);
        left.retain(|(other, _)| *other != fault);
        faults.push(fault);
    }

    let counts = |fault: &str, weight: f64| if faults.contains(&fault) { weight } else { 0.0 };
    let urgency = counts("brake", 2.0) + counts("chain", 1.0) + 0.8 * faults.len() as f64 + chance.normal(0.45);
    let judged = day + 14 < DAYS || chance.next() < 0.3;
    let opened = first.at(0, 0, 0, 0) + (day as i64).days() + chance.between(6 * 3_600, 22 * 3_600).seconds();
    let priority = match urgency {
        weight if weight < 1.4 => "low",
        weight if weight < 2.9 => "normal",
        _ => "urgent",
    };

    json!({
        "ticket_id": number,
        "bike_id": bike.number,
        "opened_at": opened.strftime("%Y-%m-%dT%H:%M:%S").to_string(),
        "faults": faults,
        "priority": judged.then_some(priority),
    })
}
