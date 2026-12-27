import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  Scatter,
  ScatterChart,
  XAxis,
  YAxis,
} from "recharts";

import { count } from "@/shared/lib/format";

export type Report = {
  curves: Record<string, [number, number][]>;
  confusion: { labels: string[]; counts: number[][] } | null;
  importance: [string, number][];
};

const PLOTS: Record<string, { title: string; hint: string; x: string; y: string; diagonal?: boolean }> = {
  roc: {
    title: "ROC curve",
    hint: "The further above the diagonal, the better",
    x: "False positive rate",
    y: "True positive rate",
    diagonal: true,
  },
  precision_recall: {
    title: "Precision and recall",
    hint: "How precise the model stays as it finds more",
    x: "Recall",
    y: "Precision",
  },
  calibration: {
    title: "Calibration",
    hint: "On the diagonal, a predicted 30% happens in 30% of cases",
    x: "Predicted",
    y: "Observed",
    diagonal: true,
  },
};
const config = {
  y: { label: "Value", color: "var(--chart-2)" },
  share: { label: "Share", color: "var(--chart-2)" },
} satisfies ChartConfig;
const tick = (value: number) => (Number.isInteger(value) ? String(value) : value.toFixed(1));

function Curve({ name, points }: { name: string; points: [number, number][] }) {
  const plot = PLOTS[name];
  if (!plot) return null;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>{plot.title}</CardTitle>
        <CardDescription>{plot.hint}</CardDescription>
      </CardHeader>
      <CardContent className="px-5">
        <ChartContainer config={config} className="aspect-auto h-72 w-full">
          <LineChart data={points.map(([x, y]) => ({ x, y }))} margin={{ left: 0, right: 8, top: 8, bottom: 16 }}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="x"
              type="number"
              domain={[0, 1]}
              tickFormatter={tick}
              tickCount={6}
              label={{ value: plot.x, position: "insideBottom", offset: -8, fontSize: 11 }}
            />
            <YAxis domain={[0, 1]} tickFormatter={tick} width={32} tickCount={6} />
            {plot.diagonal && (
              <ReferenceLine
                segment={[
                  { x: 0, y: 0 },
                  { x: 1, y: 1 },
                ]}
                stroke="var(--muted-foreground)"
                strokeDasharray="4 4"
              />
            )}
            <ChartTooltip
              content={
                <ChartTooltipContent
                  labelFormatter={(_, items) => `${plot.x} ${Number(items[0]?.payload.x ?? 0).toFixed(3)}`}
                />
              }
            />
            <Line
              dataKey="y"
              name={plot.y}
              stroke="var(--color-y)"
              strokeWidth={3}
              dot={points.length < 15}
              isAnimationActive={false}
            />
          </LineChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}

function Confusion({ labels, counts }: NonNullable<Report["confusion"]>) {
  const total = Math.max(...counts.flat(), 1);
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>Confusion matrix</CardTitle>
        <CardDescription>Rows are the truth, columns the prediction</CardDescription>
      </CardHeader>
      <CardContent className="overflow-auto px-5">
        <table className="w-full border-separate border-spacing-1 text-center text-sm">
          <thead>
            <tr>
              {/* As narrow as its labels, so that the counts fill the card like the plots beside them. */}
              <th aria-label="Actual by predicted" className="w-px" />
              {labels.map((label) => (
                <th key={label} className="pb-1 font-mono text-xs font-normal text-muted-foreground">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {counts.map((row, truth) => (
              <tr key={labels[truth]}>
                <th className="pr-2 text-right font-mono text-xs font-normal whitespace-nowrap text-muted-foreground">
                  {labels[truth]}
                </th>
                {row.map((value, predicted) => (
                  <td
                    key={labels[predicted]}
                    className="h-16 rounded-md border text-base font-bold tabular-nums"
                    style={{
                      background: `color-mix(in oklab, var(${truth === predicted ? "--chart-2" : "--chart-1"}) ${Math.round((value / total) * 45) + 4}%, var(--card))`,
                    }}
                  >
                    {count(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

export function Importance({ items }: { items: [string, number][] }) {
  const data = items.slice(0, 12).map(([name, share]) => ({ name, share }));
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>Feature importance</CardTitle>
        <CardDescription>The share of each input column in the decisions of the estimator</CardDescription>
      </CardHeader>
      <CardContent className="px-5">
        <ChartContainer config={config} className="aspect-auto w-full" style={{ height: data.length * 26 + 24 }}>
          <BarChart data={data} layout="vertical" margin={{ left: 0, right: 24 }}>
            <XAxis type="number" hide />
            <YAxis
              type="category"
              dataKey="name"
              width={150}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 11, fontFamily: "var(--font-mono)" }}
            />
            <ChartTooltip
              content={<ChartTooltipContent formatter={(value) => `${(Number(value) * 100).toFixed(1)}%`} />}
            />
            <Bar
              dataKey="share"
              fill="var(--color-share)"
              stroke="var(--border)"
              strokeWidth={2}
              radius={3}
              barSize={16}
              isAnimationActive={false}
            />
          </BarChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}

function ActualPredicted({ points }: { points: [number, number][] }) {
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>Actual and predicted</CardTitle>
        <CardDescription>On the diagonal, the prediction is exact</CardDescription>
      </CardHeader>
      <CardContent className="px-5">
        <ChartContainer config={config} className="aspect-auto h-72 w-full">
          <ScatterChart margin={{ left: 0, right: 8, top: 8, bottom: 8 }}>
            <CartesianGrid />
            <XAxis type="number" dataKey="x" name="Actual" domain={["auto", "auto"]} />
            <YAxis type="number" dataKey="y" name="Predicted" domain={["auto", "auto"]} width={44} />
            <Scatter data={points.map(([x, y]) => ({ x, y }))} fill="var(--chart-2)" isAnimationActive={false} />
          </ScatterChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}

/** The plots of one evaluation, drawn from the report in its snapshot. */
export const Curves = ({ report }: { report: Report }) => (
  <div className="grid gap-4 md:grid-cols-2">
    {Object.entries(report.curves).map(([name, points]) =>
      name === "actual_predicted" ? (
        <ActualPredicted key={name} points={points} />
      ) : (
        <Curve key={name} name={name} points={points} />
      ),
    )}
    {report.confusion && <Confusion {...report.confusion} />}
  </div>
);
