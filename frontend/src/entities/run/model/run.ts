export const isActive = (status: string | undefined) => status === "queued" || status === "running";

/** Polling, not streaming: two seconds while a run is active, off otherwise. */
export const runFetching = (status: string | undefined) => (isActive(status) ? 2000 : false);

/** A step of a plan or of a run is a transform with what it writes, or the read of a data node from its connection. */
export const isRead = (step: { type: string }) => step.type === "input";

/** What a step does, in a few words: the data nodes that its transform writes. */
export const stepEffect = (step: { type: string; outputs: string[] }) =>
  isRead(step) ? "read from its connection" : `writes ${step.outputs.join(", ") || "nothing"}`;
