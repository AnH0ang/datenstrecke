import { HistoryIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { CheckChart, type Judged } from "@/entities/run";
import { Name } from "@/shared/kit";
import { count, figure } from "@/shared/lib/format";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";
import { Plot } from "@/widgets/evaluation-report";

import {
  averageLine,
  type Drift,
  type DriftBuild,
  type DriftColumn,
  driftLine,
  MEASURES,
  measureText,
  type Scored,
  versionMarks,
} from "../model/drift";
import { DriftBars } from "./DriftBars";

/** A line over the builds, or the reason why there is none. */
const OverTime = ({ line, builds, children }: { line: Judged[]; builds: DriftBuild[]; children: ReactNode }) => (
  <div className="space-y-2 border-t border-border/20 pt-4">
    <h4 className="text-sm font-bold">Over the last builds</h4>
    {line.length > 1 ? (
      <CheckChart results={line} marks={versionMarks(builds)} className="h-28" />
    ) : (
      <p className="flex items-start gap-2 text-xs text-muted-foreground">
        <HistoryIcon className="mt-px size-3.5 shrink-0" /> {children}
      </p>
    )}
  </div>
);

/** One column beside the training data, and how it moved from build to build. */
export function ColumnCard({ column, scored }: { column: DriftColumn; scored: Scored }) {
  return (
    <Plot
      title={<span className="font-mono text-[0.9375rem]">{column.name}</span>}
      hint={
        <span title={MEASURES[column.measure].hint}>
          {measureText(column)}
          {column.kind === "text" && ". Free text is compared by its length"}
        </span>
      }
    >
      <div className="space-y-4">
        <DriftBars bars={column.bars} kind={column.kind} names={{ before: "Training data", after: scored.node }} />
        <OverTime line={driftLine(scored.builds, column.name)} builds={scored.builds}>
          {!scored.checked
            ? "Add a drift check to the dataset. It then measures every build, and can warn."
            : column.judged
              ? "The drift check has measured this column in fewer than two builds."
              : "The drift check leaves this column out. Add it to its columns to follow it."}
        </OverTime>
      </div>
    </Plot>
  );
}

/** What the model says now against what it said when it was measured. */
export function PredictionCard({ drift, scored }: { drift: Drift; scored: Scored }) {
  const { predictions } = drift;
  const [picked, setPicked] = useState("");
  const column = predictions.columns.find((item) => item.name === picked) ?? predictions.columns[0];
  if (!column) return null;
  return (
    <Plot
      title="Predictions"
      hint={
        predictions.learned
          ? "What the model says now, and what it says about rows that it learned from. It is surer about those"
          : `What the model says now, and what it says about ${count(predictions.rows)} rows of ${predictions.source}`
      }
      action={
        predictions.columns.length > 1 && (
          <Select value={column.name} onValueChange={setPicked}>
            <SelectTrigger size="sm" aria-label="Predicted column" className="font-mono text-[0.8125rem]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {predictions.columns.map(({ name }) => (
                <SelectItem key={name} value={name} className="font-mono text-[0.8125rem]">
                  {name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )
      }
    >
      <div className="space-y-4">
        <p className="text-sm">
          <Name>{column.name}</Name> has {MEASURES[column.measure].title} {figure(column.value)}
          {column.status === "passed"
            ? ", so it says about the same as before."
            : ", so it says something else than before."}
        </p>
        <DriftBars bars={column.bars} kind={column.kind} names={{ before: predictions.source, after: scored.node }} />
        <OverTime line={averageLine(scored.builds, column.name)} builds={scored.builds}>
          The average prediction of each build shows up here from the second build on.
        </OverTime>
      </div>
    </Plot>
  );
}
