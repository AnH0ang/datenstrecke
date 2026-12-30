import { t } from "@lingui/core/macro";

export const isActive = (status: string | undefined) => status === "queued" || status === "running";

/** Polling, not streaming: two seconds while a run is active, off otherwise. */
export const runFetching = (status: string | undefined) => (isActive(status) ? 2000 : false);

/** What a run was asked to build, in words. */
export const runTargets = ({ targets }: { targets: string[] }) => targets.join(", ") || t`everything stale`;

/** A step of a plan or of a run is a transform with what it writes, or the read of a dataset from its connection. */
export const isRead = (step: { type: string }) => step.type === "input";

/** What a step does, in a few words: the datasets that its transform writes. */
export const stepEffect = (step: { type: string; outputs: string[] }) =>
  isRead(step)
    ? t`read from its connection`
    : step.outputs.length
      ? t`writes ${step.outputs.join(", ")}`
      : t`writes nothing`;
