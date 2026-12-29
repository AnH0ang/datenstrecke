import { Link } from "@tanstack/react-router";
import { CircleCheckIcon, CircleXIcon, MinusCircleIcon, TriangleAlertIcon } from "lucide-react";
import type { ReactNode } from "react";

import { branchOf, useEnvironment } from "@/entities/environment";
import type { FlowGraph } from "@/entities/flow";
import { CheckList } from "@/entities/run";
import { errorText } from "@/shared/api";
import { Name, StatusBadge, type Tone } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Spinner } from "@/shared/ui/spinner";

import { type Proof, rowsText } from "../model/proof";
import type { Try } from "../model/tries";
import { useProof } from "../model/use-proof";
import { type Pick, Prose } from "./Prose";

const VERDICTS: Record<Proof["verdict"], { tone: Tone; text: string }> = {
  good: { tone: "success", text: "Nothing failed" },
  warned: { tone: "warning", text: "Warning" },
  held: { tone: "warning", text: "Waits for approval" },
  failed: { tone: "destructive", text: "Failed" },
};
const ICONS = {
  good: <CircleCheckIcon className="mt-0.5 size-4 shrink-0 text-success-ink" />,
  warn: <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning-ink" />,
  bad: <CircleXIcon className="mt-0.5 size-4 shrink-0 text-destructive-ink" />,
  open: <MinusCircleIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />,
};

const Line = ({ state, title, children }: { state: keyof typeof ICONS; title: ReactNode; children?: ReactNode }) => (
  <li className="flex items-start gap-2">
    {ICONS[state]}
    <div className="min-w-0 flex-1 space-y-1">
      <p>{title}</p>
      {children}
    </div>
  </li>
);

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="space-y-2 border-t px-3 py-2.5" aria-label={title}>
    <h3 className="font-bold">{title}</h3>
    {children}
  </section>
);

const Said = ({ children }: { children: string }) => (
  <p className="max-h-32 overflow-auto text-xs wrap-break-word whitespace-pre-wrap text-muted-foreground">{children}</p>
);

/** What came out of a try. The API gives every number here, and what nobody has checked stands at the end. */
export function TryCard({
  id,
  tried,
  graph,
  onPick,
  children,
}: {
  id: string;
  tried: Try;
  graph: FlowGraph;
  onPick: Pick;
  children?: ReactNode;
}) {
  const { project } = useEnvironment();
  const { run, proof, error } = useProof(id, tried);
  const { env } = tried;
  const verdict = proof && VERDICTS[proof.verdict];
  const steps = run?.nodes.length ?? 0;
  const done = run?.nodes.filter((node) => !["queued", "running", "waiting"].includes(node.status)).length ?? 0;
  const building = tried.run !== "" && (!steps || done < steps);
  return (
    <section
      className="overflow-hidden rounded-lg border bg-card text-sm shadow-xs"
      aria-label={`Tried on ${branchOf(env)}`}
    >
      <div className="flex min-h-10 flex-wrap items-center justify-between gap-2 border-b px-3 py-1.5">
        <h2 className="min-w-0 truncate font-bold">
          Tried on <Name>{branchOf(env)}</Name>
        </h2>
        {verdict ? (
          <StatusBadge tone={verdict.tone}>{verdict.text}</StatusBadge>
        ) : (
          !error && <StatusBadge tone="info">{building ? "Building" : "Comparing"}</StatusBadge>
        )}
      </div>
      <div aria-live="polite">
        {proof ? (
          <Result proof={proof} graph={graph} onPick={onPick} />
        ) : error ? (
          <p className="px-3 py-2.5 wrap-break-word text-destructive-ink">{errorText(error)}</p>
        ) : (
          <p className="flex items-center gap-2 px-3 py-2.5 text-muted-foreground">
            <Spinner className="size-3.5" />
            {!building
              ? "Running the flow tests, and comparing the rows with prod"
              : steps
                ? `${done} of ${plural(steps, "step")} done`
                : "Planning the build"}
          </p>
        )}
      </div>
      <p className="flex flex-wrap gap-x-4 gap-y-1 border-t px-3 py-2 text-xs">
        {tried.run && (
          <Link
            to="/projects/$project/runs/$run"
            params={{ project, run: tried.run }}
            search={{ env }}
            className="text-info-ink hover:underline"
          >
            Open the run
          </Link>
        )}
        <Link
          to="/projects/$project/changes"
          params={{ project }}
          search={{ env }}
          className="text-info-ink hover:underline"
        >
          See the rows that differ
        </Link>
      </p>
      {children}
    </section>
  );
}

function Result({ proof, graph, onPick }: { proof: Proof; graph: FlowGraph; onPick: Pick }) {
  const { built, reused, broken, error, passed, checks, testsPassed, testsFailed, differences, same, gaps } = proof;
  const blocking = checks.filter((check) => check.severity === "error");
  return (
    <>
      <ul className="space-y-2 px-3 py-2.5">
        <Line
          state={broken.length || error ? "bad" : "good"}
          title={
            broken.length
              ? `${plural(broken.length, "step")} failed`
              : error
                ? "The build ended early"
                : built
                  ? `${plural(built, "step")} built${reused ? `, ${reused} reused` : ""}`
                  : reused
                    ? `${plural(reused, "step")} reused from an earlier build`
                    : "Saved. There was nothing to build"
          }
        >
          {error && <Said>{error}</Said>}
          {broken.map((item) => (
            <div key={item.step}>
              <Prose text={`\`${item.step}\``} graph={graph} onPick={onPick} />
              <Said>{item.error}</Said>
            </div>
          ))}
        </Line>
        {(passed > 0 || checks.length > 0) && (
          <Line
            state={blocking.length ? "bad" : checks.length ? "warn" : "good"}
            title={
              checks.length
                ? `${checks.length} of ${plural(passed + checks.length, "check")} did not pass`
                : `${plural(passed, "check")} passed`
            }
          >
            {checks.length > 0 && <CheckList checks={checks} />}
          </Line>
        )}
        {testsPassed + testsFailed.length > 0 && (
          <Line
            state={testsFailed.length ? "bad" : "good"}
            title={
              testsFailed.length
                ? `${testsFailed.length} of ${plural(testsPassed + testsFailed.length, "flow test")} failed`
                : `${plural(testsPassed, "flow test")} passed`
            }
          >
            {testsFailed.map((test) => (
              <div key={`${test.file} ${test.name}`}>
                <p className="font-mono text-[0.8125rem]">{test.name || test.file}</p>
                <Said>{test.message}</Said>
              </div>
            ))}
          </Line>
        )}
      </ul>
      {(differences.length > 0 || same.length > 0) && (
        <Part title="Against prod">
          {differences.length > 0 && (
            <ul className="space-y-1.5">
              {differences.map((item) => (
                <li key={item.dataset} className="flex flex-wrap items-baseline justify-between gap-x-3">
                  <Prose text={`\`${item.dataset}\``} graph={graph} onPick={onPick} />
                  <span className="tabular-nums">{item.text}</span>
                  <span className="w-full text-xs text-muted-foreground">
                    {[
                      rowsText(item),
                      ...item.columns.map(({ name, before, after }) =>
                        !before ? `new column ${name}` : after ? `${name} is now ${after}` : `column ${name} is gone`,
                      ),
                    ]
                      .filter(Boolean)
                      .join(", ")}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {same.length > 0 && (
            <Prose
              text={`The same as in prod: ${same.map((name) => `\`${name}\``).join(", ")}`}
              graph={graph}
              onPick={onPick}
            />
          )}
          {differences.some((item) => item.before !== null) && (
            <p className="text-xs text-muted-foreground">
              A branch can have other parameters and connections than prod. That shows up as a difference, too.
            </p>
          )}
        </Part>
      )}
      {gaps.length > 0 && (
        <Part title="Not checked">
          <ul className="space-y-1.5">
            {gaps.map(({ text, problem }) => (
              <Line key={text} state="open" title={<Prose text={text} graph={graph} onPick={onPick} />}>
                {problem && <Said>{problem}</Said>}
              </Line>
            ))}
          </ul>
        </Part>
      )}
    </>
  );
}
