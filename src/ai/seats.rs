use std::collections::HashMap;
use std::sync::{Arc, Mutex, PoisonError};

use laravel::config::Section;
use laravel::container::singleton;
use laravel::str::Uuid;

use crate::config::AssistantLimits;
use crate::support::Problem;

/// Answers that one person gets at the same time, such as in two browsers.
const EACH: usize = 3;

/// The answers that this process writes now. Each one holds memory and a connection to a language model, for minutes.
#[derive(Clone)]
pub struct Seats {
    count: usize,
    taken: Arc<Mutex<HashMap<Uuid, usize>>>,
}

#[singleton]
async fn seats(limits: Section<AssistantLimits>) -> laravel::Result<Seats> {
    Ok(Seats::new(limits.answers))
}

impl Seats {
    pub fn new(count: usize) -> Self {
        Self {
            count,
            taken: Arc::default(),
        }
    }

    /// A seat for one answer. It is free again when it is dropped.
    pub fn take(&self, person: Uuid) -> Result<Seat, Problem> {
        let mut taken = self.taken.lock().unwrap_or_else(PoisonError::into_inner);

        if taken.get(&person).is_some_and(|own| *own >= EACH) {
            return Err(Problem::unavailable(
                "assistant_busy",
                "The assistant still writes other answers for you. Stop one of them, or wait a moment",
            ));
        }
        if taken.values().sum::<usize>() >= self.count {
            return Err(Problem::unavailable(
                "assistant_busy",
                "The assistant is busy with other people. Try again in a moment",
            ));
        }

        *taken.entry(person).or_default() += 1;

        Ok(Seat {
            seats: self.clone(),
            person,
        })
    }
}

pub struct Seat {
    seats: Seats,
    person: Uuid,
}

impl Drop for Seat {
    fn drop(&mut self) {
        let mut taken = self.seats.taken.lock().unwrap_or_else(PoisonError::into_inner);

        if let Some(own) = taken.get_mut(&self.person) {
            *own -= 1;

            if *own == 0 {
                taken.remove(&self.person);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_seat_is_free_again_after_its_answer() {
        let (seats, ada, grace) = (Seats::new(1), Uuid::now_v7(), Uuid::now_v7());
        let seat = seats.take(ada).unwrap();

        assert!(seats.take(grace).is_err());
        drop(seat);
        assert!(seats.take(grace).is_ok());
    }

    #[test]
    fn nobody_takes_all_seats() {
        let (seats, ada) = (Seats::new(10), Uuid::now_v7());
        let own: Vec<_> = (0..EACH).map(|_| seats.take(ada).unwrap()).collect();

        assert!(seats.take(ada).is_err());
        assert!(seats.take(Uuid::now_v7()).is_ok());
        drop(own);
        assert!(seats.take(ada).is_ok());
    }
}
