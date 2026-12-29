use laravel::config::queue::{Queue, RedisQueue};
use laravel::config::{self, Env};
use laravel::time::ToSpan;

/// A build is many short jobs that wait for each other, so a worker has to take one the moment it is pushed.
#[config::section]
fn queue(env: &Env) -> Queue {
    let mut queue = Queue::from_env(env);

    queue.add_connection("redis", RedisQueue::from_env(env).block_for(5.seconds()));

    queue
}
