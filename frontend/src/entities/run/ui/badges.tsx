import { CircleCheckIcon, CircleXIcon, ClockIcon, TriangleAlertIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { CheckResult } from "@/shared/api";
import { StatusBadge, type Tone } from "@/shared/kit";

const RUN: Record<string, Tone> = {
  queued: "neutral",
  running: "info",
  succeeded: "success",
  failed: "destructive",
  cancelled: "neutral",
};
const EXECUTION: Record<string, Tone> = {
  queued: "neutral",
  running: "info",
  waiting: "warning",
  built: "success",
  reused: "neutral",
  kept: "neutral",
  inlined: "neutral",
  failed: "destructive",
  skipped: "neutral",
};
const CHECKS: Record<string, { tone: Tone; label: string }> = {
  none: { tone: "neutral", label: "No checks" },
  passed: { tone: "success", label: "Passed" },
  warned: { tone: "warning", label: "Warning" },
  failed: { tone: "destructive", label: "Failed" },
  waiting: { tone: "warning", label: "Waiting" },
};

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export const executionTone = (status: string): Tone => EXECUTION[status] ?? "neutral";
export const checkTone = (status: string): Tone => CHECKS[status]?.tone ?? "neutral";

export const RunBadge = ({ status, waiting }: { status: string; waiting?: boolean }) =>
  waiting && status === "running" ? (
    <StatusBadge tone="warning">Waiting for approval</StatusBadge>
  ) : (
    <StatusBadge tone={RUN[status] ?? "neutral"}>{capital(status)}</StatusBadge>
  );

export const ExecutionBadge = ({ status }: { status: string }) => (
  <StatusBadge tone={executionTone(status)}>{status}</StatusBadge>
);

export const CheckBadge = ({ status }: { status: string }) => (
  <StatusBadge tone={checkTone(status)}>{CHECKS[status]?.label ?? status}</StatusBadge>
);

function CheckIcon({ check }: { check: CheckResult }) {
  if (check.status === "passed")
    return <CircleCheckIcon className="mt-0.5 size-4 shrink-0 text-success-ink" aria-label="Passed" />;
  if (check.status === "waiting")
    return <ClockIcon className="mt-0.5 size-4 shrink-0 text-warning-ink" aria-label="Waiting" />;
  if (check.severity === "warn")
    return <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning-ink" aria-label="Warning" />;
  return <CircleXIcon className="mt-0.5 size-4 shrink-0 text-destructive-ink" aria-label="Failed" />;
}

/** The checks of data nodes, each with what it found. */
export const CheckList = ({
  checks,
  action,
}: {
  checks: CheckResult[];
  action?: (check: CheckResult) => ReactNode;
}) => (
  <ul className="space-y-3">
    {checks.map((check) => (
      <li key={`${check.node}-${check.index}`} className="flex items-start gap-2 text-sm">
        <CheckIcon check={check} />
        <div className="min-w-0 flex-1">
          <div className="font-mono text-[13px] wrap-break-word">{check.label}</div>
          {check.detail && <div className="text-muted-foreground">{check.detail}</div>}
        </div>
        {action?.(check)}
      </li>
    ))}
  </ul>
);
