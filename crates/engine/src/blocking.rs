use std::sync::LazyLock;

use tokio::runtime::{Builder, Runtime};
use tokio::task::block_in_place;

/// The engine computes on threads that may wait. What is asynchronous underneath, such as a bucket or a database, is
/// waited for here.
static RUNTIME: LazyLock<Runtime> = LazyLock::new(|| {
    Builder::new_multi_thread()
        .worker_threads(2)
        .thread_name("engine-io")
        .enable_all()
        .build()
        .expect("threads can be started")
});

/// Waits for a future, best on a thread that is there for it. A task of another runtime can also end up here, for
/// example with a line of a log that goes into a bucket. Its other tasks then move to another thread meanwhile.
pub fn wait<F: Future>(future: F) -> F::Output {
    block_in_place(|| RUNTIME.block_on(future))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_task_of_another_runtime_can_wait() {
        let other = Builder::new_multi_thread().worker_threads(1).build().unwrap();
        let found = other.block_on(async { tokio::spawn(async { wait(async { 7 }) }).await });

        assert_eq!((found.unwrap(), wait(async { 7 })), (7, 7));
    }
}
