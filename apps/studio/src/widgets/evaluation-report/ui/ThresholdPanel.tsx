import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { type ReactNode, useMemo, useState } from "react";

import { count, fixed, metric, percent } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Input } from "@datenstrecke/ui/components/input";
import { Slider } from "@datenstrecke/ui/components/slider";

import { type Profit, type Report, short } from "../model/report";
import { bestAt, countsOf, isWorth, metricsAt, pickedAt, profitAt } from "../model/threshold";
import { type Cell, Confusion } from "./Confusion";
import { Lines } from "./Lines";
import { Plot } from "./Plot";

const WORTH: [keyof Profit, string][] = [
  ["true_positive", t`Found`],
  ["false_positive", t`False alarm`],
  ["false_negative", t`Missed`],
  ["true_negative", t`Rightly left alone`],
];

/** A number that may be half typed, such as a minus sign, without being taken for 0. */
function Amount({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <Input
      inputMode="decimal"
      className="h-8 tabular-nums"
      value={draft ?? String(value)}
      onChange={(event) => {
        const text = event.target.value;
        setDraft(text);
        if (text.trim() !== "" && Number.isFinite(Number(text))) onChange(Number(text));
      }}
      onBlur={() => setDraft(null)}
    />
  );
}

type Props = {
  report: Report;
  threshold: number;
  onThreshold: (threshold: number) => void;
  profit: Profit;
  onProfit: (profit: Profit) => void;
  onPick?: ((cell: Cell) => void) | undefined;
  blocked?: string | undefined;
  /** What can be done with the chosen threshold, such as using it in the flow. */
  action?: ReactNode;
};

/** Where to draw the line between the two classes: what it does to the errors, and what the errors cost. */
export function ThresholdPanel(props: Props) {
  const { report, threshold, onThreshold, profit, onProfit, onPick, blocked, action } = props;
  const rows = useMemo(() => report.thresholds.map(countsOf), [report]);
  const place = Math.max(
    rows.findIndex((row) => row.at === threshold),
    0,
  );
  const [now, used] = [rows[place], rows.find((row) => row.at === report.threshold)];
  if (!now || !used) return null;
  const worth = isWorth(profit);
  const labels = report.confusion?.labels ?? ["no", "yes"];
  const outcome = labels[1] ?? "";
  const [chosen, before] = [metricsAt(now), metricsAt(used)];
  const pick = (score: Parameters<typeof bestAt>[1]) => onThreshold(rows[bestAt(rows, score)]?.at ?? threshold);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Plot
        title={t`Threshold`}
        hint={
          <Trans>
            From this probability on, a row is predicted as <span className="font-mono text-[0.93em]">{outcome}</span>
          </Trans>
        }
        className="md:col-span-2"
        action={action}
      >
        <div className="grid items-center gap-6 lg:grid-cols-[minmax(0,1fr)_auto]">
          <div className="space-y-4">
            <div className="flex items-center gap-4">
              <Slider
                aria-label={t`Threshold`}
                aria-valuetext={short(now.at)}
                min={0}
                max={rows.length - 1}
                value={[place]}
                onValueChange={([next = 0]) => onThreshold(rows[next]?.at ?? threshold)}
              />
              <output className="w-14 shrink-0 text-right text-2xl font-extrabold tabular-nums">{short(now.at)}</output>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="xs" variant="outline" onClick={() => onThreshold(used.at)} disabled={now === used}>
                <Trans>In use: {short(used.at)}</Trans>
              </Button>
              <Button size="xs" variant="outline" onClick={() => pick((row) => metricsAt(row).f1 ?? 0)}>
                <Trans>Best f1</Trans>
              </Button>
              <Button size="xs" variant="outline" onClick={() => pick((row) => metricsAt(row).accuracy ?? 0)}>
                <Trans>Best accuracy</Trans>
              </Button>
              {worth && (
                <Button size="xs" variant="outline" onClick={() => pick((row) => profitAt(row, profit))}>
                  <Trans>Highest profit</Trans>
                </Button>
              )}
            </div>
          </div>
          <dl className="flex flex-wrap gap-x-8 gap-y-3">
            {Object.entries({ ...chosen, picked: pickedAt(now) }).map(([name, value]) => {
              const change = value - (name === "picked" ? pickedAt(used) : (before[name] ?? 0));
              return (
                <div key={name}>
                  <dt className="font-mono text-xs text-muted-foreground">{name}</dt>
                  <dd className="text-lg font-bold tabular-nums">
                    {name === "picked" ? percent(value, 1) : metric(value)}
                  </dd>
                  <dd className="h-4 text-xs text-muted-foreground tabular-nums">
                    {Math.abs(change) >= 0.0005 && `${change > 0 ? "+" : "−"}${fixed(Math.abs(change), 3)}`}
                  </dd>
                </div>
              );
            })}
          </dl>
        </div>
      </Plot>
      <Plot
        title={t`Confusion matrix`}
        hint={t`At a threshold of ${short(now.at)}. Rows are the truth, columns the prediction`}
      >
        <Confusion
          labels={labels}
          counts={[
            [now.tn, now.fp],
            [now.fn, now.tp],
          ]}
          onPick={onPick}
          blocked={blocked}
        />
      </Plot>
      <Plot
        title={t`Profit`}
        hint={t`What one prediction of each kind brings in. A cost is a negative number`}
        action={
          worth && (
            <span className="text-right">
              <span className="block text-xl font-extrabold tabular-nums">
                {count(Math.round(profitAt(now, profit)))}
              </span>
              <span className="block text-xs text-muted-foreground">
                <Trans>from {count(report.rows)} rows</Trans>
              </span>
            </span>
          )
        }
      >
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            {WORTH.map(([name, label]) => (
              <label key={name} className="space-y-1 text-xs text-muted-foreground">
                {label}
                <Amount value={profit[name]} onChange={(value) => onProfit({ ...profit, [name]: value })} />
              </label>
            ))}
          </div>
          {worth ? (
            <Lines
              curves={{ profit: rows.map((row) => [row.at, profitAt(row, profit)]) }}
              x={t`Threshold`}
              y={t`Profit`}
              unit="across"
              level={0}
              mark={{ x: now.at, label: short(now.at) }}
            />
          ) : (
            <p className="text-sm text-muted-foreground">
              <Trans>
                Give at least one value to see which threshold pays off. To keep them, set{" "}
                <span className="font-mono text-[0.93em]">profit</span> on the evaluate transform.
              </Trans>
            </p>
          )}
        </div>
      </Plot>
    </div>
  );
}
