import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useState } from "react";
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  Scatter,
  ScatterChart,
  XAxis,
  YAxis,
  type YAxisProps,
} from "recharts";

import type { Training, Trial } from "@/shared/api";
import { metric } from "@/shared/lib/format";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { type ChartConfig, ChartContainer, ChartTooltip } from "@datenstrecke/ui/components/chart";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";

import { bestAt, bestSoFar, isWide, paramsOf, powersAround, short, tickFormat } from "../model/search";
import { Better } from "./Better";
import { candidateName } from "./Leaderboard";

const config = { value: { label: t`Value`, color: "var(--chart-2)" } } satisfies ChartConfig;
/** Trials can lie on top of each other, so the dots let each other show through. */
const Dot = ({ cx, cy }: { cx?: number; cy?: number }) => (
  <circle cx={cx} cy={cy} r={5} fill="var(--chart-2)" fillOpacity={0.55} stroke="var(--card)" />
);
const winner = { r: 7, fill: "var(--chart-2)", stroke: "var(--foreground)", strokeWidth: 2 };
/** The values are often close together, so the axis starts near the lowest one. */
const axisOf = (values: number[]): YAxisProps => ({
  domain: ["auto", "auto"],
  width: 56,
  tickFormatter: tickFormat(values),
  tickCount: 5,
});

type Shown = { number: number; value: number; params: Record<string, unknown> };

/** All that is known about the trial under the pointer. */
function TrialTip({ active, payload, main }: { active?: boolean; payload?: { payload: Shown }[]; main: string }) {
  const trial = payload?.[0]?.payload;
  if (!active || !trial) return null;
  return (
    <div className="grid gap-1 rounded-lg border bg-secondary-background px-2.5 py-1.5 text-xs shadow-xs">
      <span className="font-bold">
        <Trans>Trial {trial.number}</Trans>
      </span>
      {[[main, metric(trial.value)], ...Object.entries(trial.params).map(([name, value]) => [name, short(value)])].map(
        ([name, value]) => (
          <span key={name} className="flex justify-between gap-6">
            <span className="font-mono text-muted-foreground">{name}</span>
            <span className="tabular-nums">{value}</span>
          </span>
        ),
      )}
    </div>
  );
}

function Pick({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: [string, string][];
  onChange: (value: string) => void;
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger size="sm" aria-label={label} className="min-w-40">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map(([name, text]) => (
          <SelectItem key={name} value={name}>
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** What the search tried: how the best value grew, and how the value depends on one parameter. */
export function Search({ training }: { training: Training }) {
  const { trials: all, metric: main, minimize } = training;
  const candidates = [...new Set(all.map((trial) => trial.candidate))];
  const [candidate, setCandidate] = useState(
    training.leaderboard.find((entry) => candidates.includes(entry.name))?.name ?? candidates[0] ?? "",
  );
  const trials = all.filter((trial) => trial.candidate === candidate);
  return (
    <section className="space-y-4" aria-label={t`Parameter search`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-extrabold tracking-tight">
            <Trans>Parameter search</Trans>
          </h2>
          <p className="text-sm text-muted-foreground">
            {candidates.length > 1
              ? t`${plural(all.length, { one: "# trial", other: "# trials" })} for ${plural(candidates.length, { one: "# algorithm", other: "# algorithms" })}.`
              : plural(all.length, { one: "# trial.", other: "# trials." })}{" "}
            <Better metric={main} minimize={minimize} />
          </p>
        </div>
        {candidates.length > 1 && (
          <Pick
            label={t`Algorithm`}
            value={candidate}
            onChange={setCandidate}
            options={candidates.map((name) => [name, candidateName(name)])}
          />
        )}
      </div>
      {/* Another algorithm has other parameters, so the choice of one starts again. */}
      <div key={candidate} className="grid gap-4 lg:grid-cols-2">
        <Progress trials={trials} main={main} minimize={minimize} />
        <ByParameter trials={trials} main={main} minimize={minimize} />
      </div>
    </section>
  );
}

type PlotProps = { trials: Trial[]; main: string; minimize: boolean };

function Progress({ trials, main, minimize }: PlotProps) {
  const values = trials.map((trial) => trial.value);
  const best = bestSoFar(values, minimize);
  const top = bestAt(values, minimize);
  const data = trials.map((trial, index) => ({ number: index + 1, best: best[index], ...trial }));
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Progress</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>Each dot is a trial, and the line is the best one so far</Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5">
        <ChartContainer config={config} className="aspect-auto h-64 w-full">
          <ComposedChart data={data} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="number"
              type="number"
              domain={[1, Math.max(trials.length, 2)]}
              allowDecimals={false}
              label={{ value: t`Trial`, position: "insideBottom", offset: -8, fontSize: 11 }}
            />
            <YAxis {...axisOf(values)} />
            <ChartTooltip content={<TrialTip main={main} />} />
            <Line
              dataKey="best"
              type="stepAfter"
              stroke="var(--chart-2)"
              strokeWidth={2}
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
            <Scatter dataKey="value" shape={Dot} isAnimationActive={false} />
            <ReferenceDot x={top + 1} y={values[top] ?? 0} {...winner} />
          </ComposedChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}

function ByParameter({ trials, main, minimize }: PlotProps) {
  const params = paramsOf(trials);
  const [name, setName] = useState(params[0]?.name ?? "");
  const numeric = params.find((item) => item.name === name)?.numeric ?? true;
  const data = trials
    .map((trial, index) => ({ number: index + 1, at: trial.params[name], ...trial }))
    .filter((item) => item.at !== undefined)
    .map((item) => (numeric ? item : { ...item, at: String(item.at) }));
  const wide = numeric && isWide(data.map((item) => Number(item.at)));
  const powers = wide ? powersAround(data.map((item) => Number(item.at))) : [];
  const top =
    data[
      bestAt(
        data.map((item) => item.value),
        minimize,
      )
    ];
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>By parameter</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>Where the best trials lie. At an edge, try a wider range</Trans>
        </CardDescription>
        <CardAction>
          <Pick
            label={t`Parameter`}
            value={name}
            onChange={setName}
            options={params.map((item) => [item.name, item.name])}
          />
        </CardAction>
      </CardHeader>
      <CardContent className="px-5">
        <ChartContainer config={config} className="aspect-auto h-64 w-full">
          <ScatterChart data={data} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="at"
              type={numeric ? "number" : "category"}
              scale={wide ? "log" : "auto"}
              domain={wide ? [powers[0] ?? 0, powers.at(-1) ?? 1] : numeric ? ["auto", "auto"] : undefined}
              ticks={wide ? powers : undefined}
              allowDuplicatedCategory={false}
              padding={{ left: 12, right: 12 }}
              tickFormatter={short}
              label={{
                value: wide ? t`${name}, logarithmic` : name,
                position: "insideBottom",
                offset: -8,
                fontSize: 11,
              }}
            />
            <YAxis dataKey="value" {...axisOf(data.map((item) => item.value))} />
            <ChartTooltip content={<TrialTip main={main} />} cursor={{ strokeDasharray: "4 4" }} />
            <Scatter shape={Dot} isAnimationActive={false} />
            {top && <ReferenceDot x={top.at as number} y={top.value} {...winner} />}
          </ScatterChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}
