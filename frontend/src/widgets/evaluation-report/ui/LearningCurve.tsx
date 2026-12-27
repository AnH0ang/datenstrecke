import { LOWER } from "../model/report";
import { Lines } from "./Lines";
import { Plot } from "./Plot";

type Stage = { rows: number; learned: Record<string, number>; measured: Record<string, number> };

/** Whether more rows would help: how the model does after a part of them. */
export function LearningCurve({ stages, metric }: { stages: Stage[]; metric: string }) {
  const [last, before] = [stages.at(-1), stages.at(-2)];
  if (!last || !before || !(metric in last.measured)) return null;
  const change = ((last.measured[metric] ?? 0) - (before.measured[metric] ?? 0)) * (LOWER.has(metric) ? -1 : 1);
  const rising = change > 0.01 * Math.abs(last.measured[metric] ?? 1);
  return (
    <Plot
      title="Learning curve"
      hint={
        rising
          ? "The model still gets better with more rows, so collecting more is worth it"
          : "The last quarter of the rows changed little. Better features help more than more rows"
      }
    >
      <Lines
        curves={{
          "on rows it did not see": stages.map((stage) => [stage.rows, stage.measured[metric] ?? 0]),
          "on rows it learned from": stages.map((stage) => [stage.rows, stage.learned[metric] ?? 0]),
        }}
        x="Rows"
        y={metric}
      />
    </Plot>
  );
}
