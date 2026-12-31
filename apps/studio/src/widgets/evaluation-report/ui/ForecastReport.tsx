import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ArrowDownIcon, ArrowUpIcon, CheckIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { Combobox } from "@/shared/kit";
import { count, metric, percent } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { keyShow, pointsOf, sameKey, scoresSort, stepsSay, timeShow } from "../model/forecast";
import { type Forecast } from "../model/report";
import { ForecastChart } from "./ForecastChart";
import { Lines } from "./Lines";
import { Plot } from "./Plot";

/** Chooses one of several series by its name. */
export const SeriesPicker = ({
  keys,
  value,
  onChange,
}: {
  keys: string[][];
  value: string[];
  onChange: (key: string[]) => void;
}) => (
  <Combobox
    label={t`Series`}
    value={keyShow(value)}
    options={keys.map((key) => ({ value: keyShow(key) }))}
    onChange={(name) => {
      const key = keys.find((item) => keyShow(item) === name);
      if (key) onChange(key);
    }}
    className="h-8 w-28 sm:w-56"
  />
);

/** The forecasts of an evaluation: one series at a time, and how good they are by distance, time and series. */
export function ForecastReport({ forecast, main }: { forecast: Forecast; main: string }) {
  const [picked, setPicked] = useState<string[] | null>(null);
  const line = forecast.lines.find((item) => picked && sameKey(item.key, picked)) ?? forecast.lines[0];
  return (
    <>
      {line && (
        <Plot
          title={t`Forecast and truth`}
          hint={
            <>
              <Trans>Each stretch between two thin lines was forecast from what was known before it</Trans>
              {forecast.lines.length < forecast.count &&
                `. ${t`The ${forecast.lines.length} largest of ${count(forecast.count)} series are drawn`}`}
            </>
          }
          action={
            forecast.lines.length > 1 && (
              <SeriesPicker keys={forecast.lines.map(({ key }) => key)} value={line.key} onChange={setPicked} />
            )
          }
        >
          <ForecastChart
            points={pointsOf(forecast, line)}
            ahead={forecast.ahead}
            every={forecast.every}
            starts={forecast.windows.map(({ start }) => start)}
            level={forecast.level ?? undefined}
          />
        </Plot>
      )}
      <ForecastScores forecast={forecast} main={main} picked={line?.key} onPick={setPicked} />
    </>
  );
}

type ScoresProps = {
  forecast: Forecast;
  main: string;
  picked?: string[] | undefined;
  onPick: (key: string[]) => void;
  /** Whether each series can be shown, and not only the ones that are drawn already. */
  anySeries?: boolean;
};

/** How good the forecasts are: by how far ahead they lie, in each backtest and for each series. */
export function ForecastScores({ forecast, main, picked, onPick, anySeries }: ScoresProps) {
  // Only the whole compares each series with its own changes, so the other parts have a metric of their own.
  const apart = forecast.steps.some(({ metrics }) => main in metrics) ? main : "mae";
  const distances = forecast.steps.map(({ step, metrics }) => [step, metrics[apart] ?? 0]);
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-2">
        {distances.length > 1 && (
          <Plot
            title={t`By distance`}
            hint={
              <Trans>
                How <Metric name={apart} /> changes with the number of steps ahead
              </Trans>
            }
          >
            <Lines curves={{ [apart]: distances }} x={t`Steps ahead`} y={apart} dots={distances.length < 32} />
          </Plot>
        )}
        <Windows forecast={forecast} main={main} />
      </div>
      {forecast.scores.length > 1 && (
        <SeriesTable forecast={forecast} main={apart} picked={picked} onPick={onPick} anySeries={anySeries ?? false} />
      )}
    </>
  );
}

const Metric = ({ name }: { name: string }) => <span className="font-mono text-[0.93em]">{name}</span>;

/** The times in the past that were forecast. */
function Windows({ forecast, main }: { forecast: Forecast; main: string }) {
  const { windows, every } = forecast;
  const known = Object.keys(windows[0]?.metrics ?? {});
  const names = [...new Set([main, "mase", "wape", "mae"])].filter((name) => known.includes(name)).slice(0, 3);
  const choosing = windows.some((window) => window.choosing);
  return (
    <Plot
      title={windows.length === 1 ? t`Backtest` : t`Backtests`}
      hint={
        choosing
          ? t`The algorithms were compared in some of them. The others, which chose nothing, measure the version`
          : t`Each forecasts ${stepsSay(forecast.horizon, every)} from what was known before`
      }
    >
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>
              <Trans>Time</Trans>
            </TableHead>
            {names.map((name) => (
              <TableHead key={name} className="text-right font-mono text-[0.8125rem]">
                {name}
              </TableHead>
            ))}
            {choosing && (
              <TableHead>
                <Trans>Used to</Trans>
              </TableHead>
            )}
          </TableRow>
        </TableHeader>
        <TableBody>
          {windows.map((window) => (
            <TableRow key={window.start}>
              <TableCell className="whitespace-nowrap">
                {timeShow(window.start, every)} – {timeShow(window.end, every)}
              </TableCell>
              {names.map((name) => (
                <TableCell key={name} className="text-right tabular-nums">
                  {metric(window.metrics[name])}
                </TableCell>
              ))}
              {choosing && (
                <TableCell className={cn(!window.choosing && "font-bold")}>
                  {window.choosing ? t`choose` : t`measure`}
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Plot>
  );
}

const SHOWN = 12;

/** The largest series with their metrics. A click shows one in the picture. */
function SeriesTable({ forecast, main, picked, onPick, anySeries }: ScoresProps) {
  const [by, setBy] = useState("");
  const [worst, setWorst] = useState(true);
  const [all, setAll] = useState(false);
  const { scores, series } = forecast;
  const known = Object.keys(scores[0]?.metrics ?? {});
  const names = [...new Set([main, "wape", "mae", "rmse", "smape"])].filter((name) => known.includes(name)).slice(0, 5);
  const sorted = scoresSort(scores, by, worst);
  const shown = all ? sorted : sorted.slice(0, SHOWN);
  const drawn = (key: string[]) => anySeries || forecast.lines.some((line) => sameKey(line.key, key));
  const sort = (name: string) => {
    if (by === name && !worst) return setBy("");
    setWorst(by !== name);
    return setBy(name);
  };
  return (
    <Plot
      title={t`By series`}
      hint={
        scores.length < forecast.count
          ? t`The ${scores.length} largest of ${count(forecast.count)} series. Click one to see it`
          : t`Click a series to see it, or a metric to sort by it`
      }
    >
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="font-mono text-[0.8125rem]">{series.join(" · ")}</TableHead>
            <TableHead className="text-right">
              <Trans>Measured</Trans>
            </TableHead>
            {names.map((name) => (
              <TableHead key={name} className="text-right" aria-sort={ariaSort(by === name, worst)}>
                <SortButton name={name} on={by === name} worst={worst} onClick={() => sort(name)} />
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map(({ key, rows, metrics }) => {
            const on = picked !== undefined && sameKey(key, picked);
            const name = keyShow(key);
            return (
              <TableRow key={name} className={cn(on && "on-main hover:bg-main")}>
                <TableCell className="max-w-72 font-mono text-[0.8125rem]">
                  {drawn(key) ? (
                    <button
                      type="button"
                      className="flex max-w-full items-center gap-1.5 hover:underline"
                      aria-pressed={on}
                      onClick={() => onPick(key)}
                    >
                      {on && <CheckIcon className="size-3.5 shrink-0" aria-hidden />}
                      <span className="truncate">{name}</span>
                    </button>
                  ) : (
                    <span className="block truncate">{name}</span>
                  )}
                </TableCell>
                <TableCell className="text-right tabular-nums">{count(rows)}</TableCell>
                {names.map((item) => (
                  <TableCell key={item} className="text-right tabular-nums">
                    {item === "wape" || item === "smape" || item === "mape"
                      ? metrics[item] === undefined
                        ? "–"
                        : percent(metrics[item], 1)
                      : metric(metrics[item])}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      {sorted.length > SHOWN && (
        <Button variant="outline" size="sm" className="mt-3" onClick={() => setAll(!all)}>
          {all ? t`Show fewer` : t`Show all ${sorted.length}`}
        </Button>
      )}
    </Plot>
  );
}

const ariaSort = (on: boolean, worst: boolean) => (on ? (worst ? "descending" : "ascending") : "none");

const SortButton = ({
  name,
  on,
  worst,
  onClick,
}: {
  name: string;
  on: boolean;
  worst: boolean;
  onClick: () => void;
}): ReactNode => (
  <button type="button" className="inline-flex items-center gap-1 font-mono text-[0.8125rem]" onClick={onClick}>
    {on && (worst ? <ArrowDownIcon className="size-3.5" /> : <ArrowUpIcon className="size-3.5" />)}
    {name}
  </button>
);
