import { t } from "@lingui/core/macro";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { type Dependence, LINES, MOST_LINES, type Report, short } from "../model/report";
import { Legend } from "./Lines";
import { Plot } from "./Plot";

function Shape({ item }: { item: Dependence }) {
  const names = Object.keys(item.average).slice(0, MOST_LINES);
  const config = Object.fromEntries(
    names.map((name, index) => [`y${index}`, { label: name || t`Prediction`, color: LINES[index]?.color ?? "" }]),
  );
  const numeric = item.values.every((value) => typeof value === "number");
  // Dates lie on a line as well, as far apart as they are.
  const dated = item.values.every((value) => typeof value === "string" && /^\d{4}-\d\d-\d\d(T|$)/.test(value));
  const show = (value: number) => (dated ? new Date(value).toISOString().slice(0, 10) : short(value));
  const rows = item.values.map((value, place) => ({
    x: dated ? Date.parse(`${String(value).slice(0, 10)}T00:00Z`) : value,
    ...Object.fromEntries(names.map((name, index) => [`y${index}`, item.average[name]?.[place] ?? null])),
    ...Object.fromEntries(item.lines.map((line, index) => [`line${index}`, line[place]])),
  }));
  const axes = (
    <>
      <CartesianGrid vertical={false} />
      <YAxis domain={["auto", "auto"]} tickFormatter={short} width={44} />
      <ChartTooltip
        content={
          <ChartTooltipContent
            labelFormatter={(_, items) => {
              const at = items[0]?.payload.x as number | string | undefined;
              return `${item.feature} ${typeof at === "number" ? show(at) : t`is ${at ?? ""}`}`;
            }}
          />
        }
      />
    </>
  );
  return (
    <div className="space-y-3">
      {names.length > 1 && <Legend names={names} />}
      <ChartContainer config={config} className="aspect-auto h-72 w-full">
        {numeric || dated ? (
          <LineChart data={rows} margin={{ left: 0, right: 8, top: 8, bottom: 16 }}>
            {axes}
            <XAxis
              dataKey="x"
              type="number"
              domain={["dataMin", "dataMax"]}
              tickFormatter={show}
              label={{ value: item.feature, position: "insideBottom", offset: -8, fontSize: 11 }}
            />
            {item.lines.map((_, index) => (
              <Line
                key={index}
                dataKey={`line${index}`}
                stroke="var(--muted-foreground)"
                strokeOpacity={0.35}
                strokeWidth={1}
                dot={false}
                activeDot={false}
                tooltipType="none"
                isAnimationActive={false}
              />
            ))}
            {names.map((name, index) => (
              <Line
                key={name}
                dataKey={`y${index}`}
                stroke={LINES[index]?.color ?? ""}
                strokeDasharray={names.length > 1 ? (LINES[index]?.dash ?? "") : ""}
                strokeWidth={3}
                dot={item.values.length < 12}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        ) : (
          <BarChart data={rows} margin={{ left: 0, right: 8, top: 8, bottom: 0 }}>
            {axes}
            <XAxis dataKey="x" tick={{ fontFamily: "var(--font-mono)", fontSize: 11 }} />
            {names.map((name, index) => (
              <Bar
                key={name}
                dataKey={`y${index}`}
                fill={LINES[index]?.color ?? ""}
                stroke="var(--border)"
                strokeWidth={2}
                radius={3}
                maxBarSize={56}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        )}
      </ChartContainer>
    </div>
  );
}

/** What the model says when only one feature changes. One feature at a time, the most important first. */
export function DependencePlot({ report }: { report: Report }) {
  const [picked, setPicked] = useState(report.dependence[0]?.feature ?? "");
  const item = report.dependence.find((other) => other.feature === picked) ?? report.dependence[0];
  if (!item) return null;
  const outcome = report.outcomes[0];
  return (
    <Plot
      title={t`Partial dependence`}
      hint={
        item.lines.length > 0
          ? outcome
            ? t`The average probability of ${outcome} while one feature changes and the rest stays. Each thin line is one row`
            : t`The average prediction while one feature changes and the rest stays. Each thin line is one row`
          : t`The average probability of each class while one feature changes and the rest stays`
      }
    >
      <div className="space-y-4">
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          spacing={1}
          className="flex-wrap"
          aria-label={t`Feature`}
          value={item.feature}
          onValueChange={(next) => next && setPicked(next)}
        >
          {report.dependence.map((other) => (
            <ToggleGroupItem key={other.feature} value={other.feature} className="font-mono text-xs">
              {other.feature}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <Shape key={item.feature} item={item} />
      </div>
    </Plot>
  );
}
