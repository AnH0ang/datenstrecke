import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { percent } from "@/shared/lib/format";

import { type Report, short } from "../model/report";
import { Plot } from "./Plot";

type Row = { name: string; value: number; spread?: number };

/** The features from top to bottom, each with a bar. A value under 0 only means that the feature is of no use. */
function Bars({ rows, shown }: { rows: Row[]; shown: (value: number) => string }) {
  const most = Math.max(...rows.map((row) => row.value + (row.spread ?? 0)), 1e-9);
  const wide = (value: number) => `${(Math.max(value, 0) / most) * 100}%`;
  return (
    <ul className="space-y-1.5">
      {rows.map(({ name, value, spread = 0 }) => (
        <li key={name} className="grid grid-cols-[9rem_minmax(0,1fr)_3.5rem] items-center gap-3 text-xs">
          <span className="truncate text-right font-mono text-[0.6875rem]" title={name}>
            {name}
          </span>
          <span className="relative h-4" aria-hidden>
            <span
              className="absolute inset-y-0 left-0 rounded-sm border bg-chart-2"
              style={{ width: wide(value), minWidth: 4 }}
            />
            {spread > 0 && (
              <span
                className="absolute top-1/2 h-2 -translate-y-1/2 border-x border-foreground bg-[linear-gradient(var(--foreground),var(--foreground))] bg-size-[100%_1.5px] bg-center bg-no-repeat"
                style={{
                  left: wide(value - spread),
                  width: `calc(${wide(value + spread)} - ${wide(value - spread)})`,
                }}
              />
            )}
          </span>
          <span className="text-right text-muted-foreground tabular-nums">{shown(value)}</span>
        </li>
      ))}
    </ul>
  );
}

/** What the estimator says itself. Not every one does, and each counts in its own way. */
export const Importance = ({ items }: { items: [string, number][] }) => (
  <Plot
    title={t`Importance inside the estimator`}
    hint={t`The share of each prepared column in its decisions, as the estimator counts it`}
  >
    <Bars rows={items.slice(0, 12).map(([name, value]) => ({ name, value }))} shown={(value) => percent(value, 1)} />
  </Plot>
);

/** What the model loses without each feature. This can be compared between all kinds of models. */
export const Losses = ({ report }: { report: Report }) => (
  <Plot
    title={t`Permutation importance`}
    hint={
      <>
        {report.minimized.includes(report.metric) ? (
          <Trans>
            How much <span className="font-mono text-[0.93em]">{report.metric}</span> grows when the values of a feature
            are shuffled.
          </Trans>
        ) : (
          <Trans>
            How much <span className="font-mono text-[0.93em]">{report.metric}</span> falls when the values of a feature
            are shuffled.
          </Trans>
        )}{" "}
        <Trans>The thin line is the spread over five tries</Trans>
      </>
    }
  >
    <Bars
      rows={report.losses.slice(0, 15).map((item) => ({ name: item.feature, value: item.loss, spread: item.spread }))}
      shown={short}
    />
  </Plot>
);
