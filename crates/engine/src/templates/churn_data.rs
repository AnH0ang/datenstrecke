//! The demo data of the churn example.

use std::path::Path;

use jiff::ToSpan;
use jiff::civil::Date;
use polars::prelude::*;

use super::chance::Chance;
use super::writing::{dates, days_between, moments, parquet_write};
use crate::Refusal;

const DAY: f64 = 86_400.0;

struct Event {
    customer: i64,
    /// Seconds after the first day began.
    second: i64,
    kind: &'static str,
    amount: f64,
}

/// Made-up customers whose churn depends on how active they are, on how long they stay and on their plan, plus noise.
pub fn seed(folder: &Path, customers: i64, first: Date, last: Date) -> Result<(), Refusal> {
    let mut chance = Chance::new(7);
    let (mut plans, mut countries) = (Vec::new(), Vec::new());
    let (mut signups, mut churns) = (Vec::new(), Vec::new());
    let mut events = Vec::new();
    let span = days_between(first, last) as f64 * DAY;
    let opened = Date::constant(2022, 1, 1);

    for customer in 1..=customers {
        let plan = chance.pick(&[("free", 0.5), ("basic", 0.3), ("pro", 0.2)]);
        let signup = opened + chance.between(0, 1_400).days();
        let interest = chance.gamma(2.0, 1.0)
            * match plan {
                "pro" => 1.6,
                "basic" => 1.1,
                _ => 0.8,
            };
        let tenure = days_between(signup, last) as f64;
        let risk = 1.0 - 0.75 * interest - 0.000_9 * (tenure - 900.0) + if plan == "free" { 0.6 } else { 0.0 };
        let churned = chance.next() < 1.0 / (1.0 + (-risk).exp());

        plans.push(plan);
        countries.push(chance.pick(&[("DE", 0.45), ("AT", 0.15), ("CH", 0.15), ("FR", 0.15), ("NL", 0.1)]));
        signups.push(signup);
        churns.push(churned);

        // Most customers who churned stop some weeks before the end, and some who stay are quiet as well.
        let quiet = chance.next() < if churned { 0.45 } else { 0.12 };
        let until = if quiet { 0.75 + 0.24 * chance.next() } else { 1.0 };

        for _ in 0..chance.count(interest * if churned { 9.0 } else { 12.0 }) {
            let kind = chance.pick(&[("view", 0.6), ("click", 0.28), ("purchase", 0.12)]);
            events.push(Event {
                customer,
                second: (chance.next() * span * until) as i64,
                kind,
                amount: if kind == "purchase" {
                    (chance.gamma(2.0, 18.0) * 100.0).round() / 100.0
                } else {
                    0.0
                },
            });
        }
    }

    let numbers: Vec<_> = (1..=customers).collect();
    let mails: Vec<_> = numbers
        .iter()
        .map(|number| format!("customer{number}@example.com"))
        .collect();
    let people = df!(
        "customer_id" => numbers,
        "email" => mails,
        "plan" => plans,
        "country" => countries,
        "signup_date" => dates(&signups)?,
        "churned" => churns,
    )?;
    parquet_write(people, &folder.join("crm/customers.parquet"))?;

    // One file per year.
    events.sort_by_key(|event| event.second);

    for year in first.year()..=last.year() {
        let begins = days_between(first, Date::constant(year, 1, 1)) * 86_400;
        let ends = days_between(first, Date::constant(year + 1, 1, 1)) * 86_400;
        let of_year: Vec<_> = events
            .iter()
            .filter(|event| (begins..ends).contains(&event.second))
            .collect();
        parquet_write(rows(&of_year, first)?, &folder.join(format!("events/{year}.parquet")))?;
    }

    Ok(())
}

fn rows(events: &[&Event], first: Date) -> PolarsResult<DataFrame> {
    let seconds: Vec<_> = events.iter().map(|event| event.second).collect();

    df!(
        "customer_id" => events.iter().map(|event| event.customer).collect::<Vec<_>>(),
        "ts" => moments(first, &seconds)?,
        "kind" => events.iter().map(|event| event.kind).collect::<Vec<_>>(),
        "amount" => events.iter().map(|event| event.amount).collect::<Vec<_>>(),
    )
}
