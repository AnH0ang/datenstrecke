import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, Scatter, ScatterChart, XAxis, YAxis } from "recharts";

import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@/shared/ui/chart";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";

import { type Curves as CurveSet, MOST_LINES, type Point, type Report, short } from "../model/report";
import { Lines, type Mark } from "./Lines";
import { Plot } from "./Plot";

type Spec = {
  title: string;
  hint: string;
  x: string;
  y: string;
  unit?: boolean | "across";
  diagonal?: boolean;
  level?: number;
};

/** The curves that tell one class from all others, in the order in which people look at them. */
export const PLOTS: Record<string, Spec> = {
  roc: {
    title: "ROC curve",
    hint: "The further above the diagonal, the better",
    x: "False positive rate",
    y: "True positive rate",
    unit: true,
    diagonal: true,
  },
  precision_recall: {
    title: "Precision and recall",
    hint: "How precise the model stays as it finds more",
    x: "Recall",
    y: "Precision",
    unit: true,
  },
  gain: {
    title: "Cumulative gain",
    hint: "Take the most likely rows first: how many of the class do they hold?",
    x: "Share of the rows",
    y: "Share of the class found",
    unit: true,
    diagonal: true,
  },
  lift: {
    title: "Lift",
    hint: "How many times better the most likely rows are than random ones",
    x: "Share of the rows",
    y: "Times better than chance",
    unit: "across",
    level: 1,
  },
  calibration: {
    title: "Calibration",
    hint: "On the diagonal, a predicted 30% happens in 30% of cases",
    x: "Predicted",
    y: "Observed",
    unit: true,
    diagonal: true,
  },
};

const config = { y: { label: "Value", color: "var(--chart-2)" } } satisfies ChartConfig;

function Dots({ points, x, y, level }: { points: Point[]; x: string; y: string; level?: number }) {
  return (
    <ChartContainer config={config} className="aspect-auto h-64 w-full">
      <ScatterChart margin={{ left: 0, right: 8, top: 8, bottom: 16 }}>
        <CartesianGrid />
        <XAxis
          type="number"
          dataKey="x"
          name={x}
          domain={["auto", "auto"]}
          tickFormatter={short}
          label={{ value: x, position: "insideBottom", offset: -8, fontSize: 11 }}
        />
        <YAxis type="number" dataKey="y" name={y} domain={["auto", "auto"]} tickFormatter={short} width={44} />
        {level === undefined ? (
          <ReferenceLine
            segment={[
              { x: Math.min(...points.flat()), y: Math.min(...points.flat()) },
              { x: Math.max(...points.flat()), y: Math.max(...points.flat()) },
            ]}
            stroke="var(--muted-foreground)"
            strokeDasharray="4 4"
          />
        ) : (
          <ReferenceLine y={level} stroke="var(--muted-foreground)" strokeDasharray="4 4" />
        )}
        <Scatter
          data={points.map(([across, up]) => ({ x: across, y: up }))}
          fill="var(--chart-2)"
          fillOpacity={0.6}
          isAnimationActive={false}
        />
      </ScatterChart>
    </ChartContainer>
  );
}

const Regression = ({ curves }: { curves: CurveSet }) => (
  <>
    {curves.actual_predicted && (
      <Plot title="Actual and predicted" hint="On the diagonal, the prediction is exact">
        <Dots points={curves.actual_predicted} x="Actual" y="Predicted" />
      </Plot>
    )}
    {curves.residuals && (
      <Plot
        title="Residuals"
        hint="Actual minus predicted. A pattern around the line is something the model has missed"
      >
        <Dots points={curves.residuals} x="Predicted" y="Residual" level={0} />
      </Plot>
    )}
    {curves.residual_density && (
      <Plot title="Spread of the residuals" hint="A tail on one side means that the model errs in that direction">
        <ChartContainer config={config} className="aspect-auto h-64 w-full">
          <BarChart
            data={curves.residual_density.map(([x, y]) => ({ x, y }))}
            margin={{ left: 0, right: 8, top: 8, bottom: 16 }}
            barCategoryGap={1}
          >
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="x"
              tickFormatter={short}
              label={{ value: "Residual", position: "insideBottom", offset: -8, fontSize: 11 }}
            />
            <YAxis tickFormatter={(value: number) => `${short(value * 100)}%`} width={40} />
            <ChartTooltip
              content={
                <ChartTooltipContent
                  labelFormatter={(_, items) => `Around ${short(Number(items[0]?.payload.x ?? 0))}`}
                  formatter={(value) => `${short(Number(value) * 100)}% of the rows`}
                />
              }
            />
            <Bar dataKey="y" fill="var(--chart-2)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ChartContainer>
      </Plot>
    )}
  </>
);

/** How the probabilities of the class and of all other rows are spread. The less they overlap, the better. */
const Density = ({ points, outcome, mark }: { points: Point[]; outcome: string; mark?: Mark | undefined }) => (
  <Plot title="Spread of the probabilities" hint="The less the two overlap, the better the model tells them apart">
    <Lines
      curves={{
        [outcome]: points.map(([x = 0, inside = 0]) => [x, inside]),
        "all others": points.map(([x = 0, , outside = 0]) => [x, outside]),
      }}
      x="Predicted probability"
      y="Share of the rows"
      unit="across"
      mark={mark}
    />
  </Plot>
);

/** Some of many names. At least one stays chosen, and no more than there are colours for. */
export function NamePicker({
  names,
  chosen,
  onChange,
  label,
}: {
  names: string[];
  chosen: string[];
  onChange: (names: string[]) => void;
  label: string;
}) {
  return (
    <ToggleGroup
      type="multiple"
      variant="outline"
      size="sm"
      spacing={1}
      className="flex-wrap"
      aria-label={label}
      value={chosen}
      onValueChange={(next: string[]) => next.length && onChange(next.slice(-MOST_LINES))}
    >
      {names.map((name) => (
        <ToggleGroupItem key={name} value={name} className="font-mono text-xs">
          {name}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}

/** The plots of one evaluation. With more than two classes, each class has curves against all others. */
export function Curves({ report, threshold }: { report: Report; threshold?: number | undefined }) {
  const classes = Object.keys(report.class_curves);
  const [picked, setPicked] = useState(classes.slice(0, MOST_LINES));
  const outcome = report.outcomes[0] ?? "";
  const mark = threshold === undefined ? undefined : { x: threshold, label: `threshold ${short(threshold)}` };
  // In the order of the classes, so that a class keeps its colour while others come and go.
  const shown = classes.filter((name) => picked.includes(name));
  const sets: Record<string, CurveSet> = classes.length
    ? Object.fromEntries(shown.map((name) => [name, report.class_curves[name] ?? {}]))
    : { [outcome]: report.curves };
  return (
    <div className="space-y-4">
      {classes.length > 1 && (
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm text-muted-foreground">Each class against all others</span>
          <NamePicker names={classes} chosen={picked} onChange={setPicked} label="Classes" />
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {Object.entries(PLOTS).map(([name, plot]) => {
          const curves = Object.fromEntries(
            Object.entries(sets).flatMap(([key, set]) => (set[name]?.length ? [[key, set[name]]] : [])),
          );
          if (!Object.keys(curves).length) return null;
          const { title, hint, ...rest } = plot;
          return (
            <Plot key={name} title={title} hint={hint}>
              <Lines curves={curves} dots={name === "calibration"} {...rest} />
            </Plot>
          );
        })}
        {report.curves.density && (
          <Density points={report.curves.density} outcome={outcome || "the class"} mark={mark} />
        )}
        <Regression curves={report.curves} />
      </div>
    </div>
  );
}
