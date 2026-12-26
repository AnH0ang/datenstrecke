export const isActive = (status: string | undefined) => status === "queued" || status === "running";

/** Polling, not streaming: two seconds while a run is active, off otherwise. */
export const runFetching = (status: string | undefined) => (isActive(status) ? 2000 : false);
