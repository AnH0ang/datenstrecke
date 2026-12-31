import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, Scatter, ScatterChart, XAxis, YAxis } from "recharts";

import { percent } from "@/shared/lib/format";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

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
    title: t`ROC curve`,
    hint: t`The further above the diagonal, the better`,
    x: t`False positive rate`,
    y: t`True positive rate`,
    unit: true,
    diagonal: true,
  },
  precision_recall: {
    title: t`Precision and recall`,
    hint: t`How precise the model stays as it finds more`,
    x: t`Recall`,
    y: t`Precision`,
    unit: true,
  },
  gain: {
    title: t`Cumulative gain`,
    hint: t`Take the most likely rows first: how many of the class do they hold?`,
    x: t`Share of the rows`,
    y: t`Share of the class found`,
    unit: true,
    diagonal: true,
  },
  lift: {
    title: t`Lift`,
    hint: t`How many times better the most likely rows are than random ones`,
    x: t`Share of the rows`,
    y: t`Times better than chance`,
    unit: "across",
    level: 1,
  },
  calibration: {
    title: t`Calibration`,
    hint: t`On the diagonal, a predicted 30% happens in 30% of cases`,
    x: t`Predicted`,
    y: t`Observed`,
    unit: true,
    diagonal: true,
  },
};

const config = { y: { label: t`Value`, color: "var(--chart-2)" } } satisfies ChartConfig;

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
      <Plot title={t`Actual and predicted`} hint={t`On the diagonal, the prediction is exact`}>
        <Dots points={curves.actual_predicted} x={t`Actual`} y={t`Predicted`} />
      </Plot>
    )}
    {curves.residuals && (
      <Plot
        title={t`Residuals`}
        hint={t`Actual minus predicted. A pattern around the line is something the model has missed`}
      >
        <Dots points={curves.residuals} x={t`Predicted`} y={t`Residual`} level={0} />
      </Plot>
    )}
    {curves.residual_density && (
      <Plot title={t`Spread of the residuals`} hint={t`A tail on one side means that the model errs in that direction`}>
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
              label={{ value: t`Residual`, position: "insideBottom", offset: -8, fontSize: 11 }}
            />
            <YAxis tickFormatter={(value: number) => percent(value)} width={40} />
            <ChartTooltip
              content={
                <ChartTooltipContent
                  labelFormatter={(_, items) => t`Around ${short(Number(items[0]?.payload.x ?? 0))}`}
                  formatter={(value) => t`${percent(Number(value), 1)} of the rows`}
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
  <Plot
    title={t`Spread of the probabilities`}
    hint={t`The less the two overlap, the better the model tells them apart`}
  >
    <Lines
      curves={{
        [outcome]: points.map(([x = 0, inside = 0]) => [x, inside]),
        [t`all others`]: points.map(([x = 0, , outside = 0]) => [x, outside]),
      }}
      x={t`Predicted probability`}
      y={t`Share of the rows`}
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
  const mark = threshold === undefined ? undefined : { x: threshold, label: t`threshold ${short(threshold)}` };
  // In the order of the classes, so that a class keeps its colour while others come and go.
  const shown = classes.filter((name) => picked.includes(name));
  const sets: Record<string, CurveSet> = classes.length
    ? Object.fromEntries(shown.map((name) => [name, report.class_curves[name] ?? {}]))
    : { [outcome]: report.curves };
  return (
    <div className="space-y-4">
      {classes.length > 1 && (
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm text-muted-foreground">
            <Trans>Each class against all others</Trans>
          </span>
          <NamePicker names={classes} chosen={picked} onChange={setPicked} label={t`Classes`} />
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
          <Density points={report.curves.density} outcome={outcome || t`the class`} mark={mark} />
        )}
        <Regression curves={report.curves} />
      </div>
    </div>
  );
}
