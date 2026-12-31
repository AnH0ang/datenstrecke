import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { errorText, modelTogetherGetOptions, type ModelTogetherGetOutput, type Version } from "@/shared/api";
import { Combobox } from "@/shared/kit";
import { percent } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Button } from "@datenstrecke/ui/components/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { Plot, short } from "@/widgets/evaluation-report";

const written = (value: unknown) => (typeof value === "number" ? short(value) : textOf(value));

const weightOf = ({ importance }: Version, feature: string) =>
  Number(importance.find(([name]) => name === feature)?.[1] ?? 0);

/** The average prediction for each pair of values, as the strength of one colour. */
function Cells({ pair, outcome }: { pair: ModelTogetherGetOutput; outcome: string }) {
  const [across = [], up = []] = pair.values;
  const [first, second] = pair.features;
  const lines = (pair.average[outcome] ?? []).map((values, place) => ({ name: written(up[place]), values }));
  // Numbers grow from the bottom to the top, as on every axis.
  if (up.every((value) => typeof value === "number")) lines.reverse();
  const known = lines.flatMap(({ values }) => values);
  const [low, high] = [Math.min(...known), Math.max(...known)];
  const show = outcome ? (value: number) => percent(value) : short;
  const tint = (part: number) => `color-mix(in oklab, var(--chart-2) ${Math.round(part * 62) + 4}%, var(--card))`;
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-xs text-muted-foreground tabular-nums">
        {show(low)}
        <span className="flex h-3 overflow-hidden rounded-xs border" aria-hidden>
          {Array.from({ length: 12 }, (_, index) => (
            <span key={index} className="w-3" style={{ background: tint(index / 11) }} />
          ))}
        </span>
        {show(high)}
        <span>{outcome ? t`probability of ${outcome}` : t`prediction`}</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0.5 text-center text-xs tabular-nums">
          <caption className="caption-bottom pt-2 font-mono text-xs text-muted-foreground">{first} →</caption>
          <thead>
            <tr>
              <th className="w-px pr-2 text-right font-mono text-xs font-normal whitespace-nowrap text-muted-foreground">
                {second} ↑
              </th>
              {across.map((value) => (
                <th key={written(value)} className="font-mono text-xs font-normal text-muted-foreground">
                  {written(value)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lines.map(({ name, values }) => (
              <tr key={name}>
                <th className="pr-2 text-right font-mono text-xs font-normal whitespace-nowrap text-muted-foreground">
                  {name}
                </th>
                {values.map((value, place) => (
                  <td
                    key={place}
                    className="h-8 min-w-11 rounded-xs"
                    style={{ background: tint(high > low ? (value - low) / (high - low) : 1) }}
                    title={`${first} ${written(across[place])}, ${second} ${name}: ${show(value)}`}
                  >
                    {show(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** What the model says when two features change at once, which the plot of one feature cannot show. */
export function TogetherCard({ node, version }: { node: string; version: Version }) {
  const { project, query } = useEnvironment();
  const { features } = version;
  // The two that matter most say the most together.
  const [a = "", b = ""] = features.toSorted((one, other) => weightOf(version, other) - weightOf(version, one));
  const [first, setFirst] = useState(a);
  const [second, setSecond] = useState(b);
  const [asked, setAsked] = useState<{ first: string; second: string } | null>(null);
  const [picked, setPicked] = useState("");
  const pair = useQuery({
    ...modelTogetherGetOptions({
      path: { project, node, fingerprint: version.snapshot.fingerprint },
      query: { ...query, first: asked?.first ?? "", second: asked?.second ?? "" },
    }),
    enabled: asked !== null,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  if (features.length < 2) return null;
  const outcomes = Object.keys(pair.data?.average ?? {});
  const outcome = outcomes.includes(picked) ? picked : (outcomes[0] ?? "");
  const options = (other: string) => features.filter((name) => name !== other).map((name) => ({ value: name }));
  return (
    <Plot
      title={t`Two features at once`}
      hint={t`The average prediction while both change and the rest stays. Where the colours do not follow one axis alone, the features depend on each other`}
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-2">
          <Combobox label={t`Across`} className="w-52" value={first} onChange={setFirst} options={options(second)} />
          <span className="text-sm">
            <Trans>and</Trans>
          </span>
          <Combobox label={t`Up`} className="w-52" value={second} onChange={setSecond} options={options(first)} />
          <Button variant="outline" disabled={pair.isFetching} onClick={() => setAsked({ first, second })}>
            {pair.isFetching && <Spinner />} <Trans>Show</Trans>
          </Button>
          {outcomes.length > 1 && (
            <Select value={outcome} onValueChange={setPicked}>
              <SelectTrigger aria-label={t`Class`} className="ml-auto font-mono text-[0.8125rem]">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {outcomes.map((name) => (
                  <SelectItem key={name} value={name} className="font-mono text-[0.8125rem]">
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </div>
        {pair.error ? (
          <p className="text-sm text-destructive-ink" role="alert">
            {errorText(pair.error)}
          </p>
        ) : (
          pair.data && <Cells pair={pair.data} outcome={outcome} />
        )}
      </div>
    </Plot>
  );
}
