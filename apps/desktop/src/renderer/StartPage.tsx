import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { CheckIcon, CircleAlertIcon } from "lucide-react";
import { useEffect, useState } from "react";

import icon from "../../../studio/public/icon.svg";
import { NOTHING, type Progress, type Step, STEPS } from "../shared/progress.ts";

const TITLES = {
  starting: "Starting datenstrecke",
  running: "Starting datenstrecke",
  stopping: "Stopping datenstrecke",
  failed: "datenstrecke has stopped",
};

function useProgress(): Progress {
  const [progress, setProgress] = useState(NOTHING);
  useEffect(() => {
    void window.desktop.progress().then(setProgress);
    return window.desktop.onProgress(setProgress);
  }, []);
  return progress;
}

export function StartPage() {
  const progress = useProgress();
  return (
    // The window has no title bar, so it is moved by its page.
    <main className="flex h-screen flex-col gap-6 p-8 pt-12 [-webkit-app-region:drag]">
      <header className="flex items-center gap-3">
        <img src={icon} alt="" className="size-12" />
        <h1 className="text-xl font-bold tracking-tight">{TITLES[progress.status]}</h1>
      </header>
      {progress.error ? <Failure {...progress.error} /> : <Steps progress={progress} />}
    </main>
  );
}

function Steps({ progress }: { progress: Progress }) {
  if (progress.status === "stopping") {
    return <p className="text-sm text-muted-foreground">What still runs is told to end. This takes a few seconds.</p>;
  }
  return (
    <>
      <ol className="divide-y rounded-lg border bg-card shadow-md">
        {(Object.keys(STEPS) as Step[]).map((step) => (
          <StepRow
            key={step}
            label={STEPS[step]}
            status={progress.done.includes(step) ? "done" : progress.running.includes(step) ? "running" : "waiting"}
          />
        ))}
      </ol>
      <p className="truncate text-xs text-muted-foreground" aria-live="polite">
        {progress.detail}
      </p>
    </>
  );
}

function StepRow({ label, status }: { label: string; status: "waiting" | "running" | "done" }) {
  return (
    <li
      aria-current={status === "running" ? "step" : undefined}
      className="flex h-11 items-center gap-3 px-4 text-sm data-[status=running]:font-semibold data-[status=waiting]:text-muted-foreground"
      data-status={status}
    >
      <span className="grid size-5 place-items-center">
        {status === "running" && <Spinner />}
        {status === "waiting" && <span className="size-2 rounded-full border border-current" />}
        {status === "done" && (
          <span className="grid size-5 place-items-center rounded-full border on-bright bg-(--success)">
            <CheckIcon className="size-3" strokeWidth={3} aria-label="Done" />
          </span>
        )}
      </span>
      {label}
    </li>
  );
}

function Failure({ message, output }: { message: string; output: string }) {
  return (
    <div className="flex min-h-0 flex-col gap-4 [-webkit-app-region:no-drag]" role="alert">
      <p className="flex items-center gap-2 text-sm font-semibold">
        <CircleAlertIcon className="size-4 shrink-0" />
        {message}
      </p>
      {output && (
        <pre className="min-h-0 overflow-auto rounded-lg border bg-card p-3 font-mono text-xs whitespace-pre-wrap">
          {output}
        </pre>
      )}
      <div className="flex gap-3">
        <Button onClick={window.desktop.retry}>Try again</Button>
        <Button variant="outline" onClick={window.desktop.logs}>
          Show logs
        </Button>
      </div>
    </div>
  );
}
