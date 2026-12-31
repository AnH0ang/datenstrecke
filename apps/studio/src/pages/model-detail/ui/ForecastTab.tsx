import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { ChartSplineIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { errorText, modelForecast, modelTrainingGetOptions, type Training, type Version } from "@/shared/api";
import { EmptyState, Loaded, Loading, Name } from "@/shared/kit";
import {
  answerPlace,
  type Forecast,
  ForecastChart,
  ForecastScores,
  Importance,
  Plot,
  pointsOf,
  sameKey,
  SeriesPicker,
  stepsSay,
  Warnings,
} from "@/widgets/evaluation-report";

import { type Known, type Plans, plansOf, plansSent } from "../model/plans";
import { ComingSteps } from "./ComingSteps";

type Props = { node: string; version: Version };

/** How the series go on, how good that was in the past, and what other plans would change. */
export function ForecastTab({ node, version }: Props) {
  const { project, query } = useEnvironment();
  const training = useQuery(
    modelTrainingGetOptions({
      path: { project, node },
      query: { ...query, fingerprint: version.snapshot.fingerprint },
    }),
  );
  return (
    <Loaded query={training}>
      {(found) =>
        found.forecast ? (
          <Found node={node} version={version} training={found} forecast={found.forecast} />
        ) : (
          <EmptyState icon={ChartSplineIcon} title={t`Version ${version.version} does not say how its series go on`}>
            <Trans>Train the model again to see it.</Trans>
          </EmptyState>
        )
      }
    </Loaded>
  );
}

type Asked = { key: string[]; plans?: ReturnType<typeof plansSent> };

/** One series as the version sees it, with other plans when there are some. The model has to be loaded for that. */
function useSeries(node: string, version: Version, body: Asked, enabled: boolean) {
  const { project, query } = useEnvironment();
  const path = { project, node, fingerprint: version.snapshot.fingerprint };
  return useQuery({
    queryKey: ["forecast", path, query.env, body],
    queryFn: async ({ signal }) => (await modelForecast({ path, query, body, signal, throwOnError: true })).data,
    enabled,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
}

function Found({ node, version, training, forecast }: Props & { training: Training; forecast: Forecast }) {
  const { allowed } = useEnvironment();
  const [picked, setPicked] = useState<string[] | null>(null);
  /** Whether somebody wants to change the plans of the series. */
  const [planning, setPlanning] = useState(false);
  /** What was asked about last, and what stands in the table. */
  const [asked, setAsked] = useState<Plans | null>(null);
  const [typed, setTyped] = useState<Plans | null>(null);
  const blocked = allowed("dataset:preview");
  const keys = forecast.scores.length ? forecast.scores.map(({ key }) => key) : forecast.lines.map(({ key }) => key);
  const key = picked ?? forecast.lines[0]?.key ?? [];
  const drawn = forecast.lines.find((line) => sameKey(line.key, key));
  const usual = useSeries(node, version, { key }, !blocked && (planning || !drawn));
  const known: Known[] = usual.data?.known ?? [];
  const plans = asked ? plansSent(known, asked) : {};
  const changed = Object.keys(plans).length > 0;
  const planned = useSeries(node, version, { key, plans }, changed);
  const answer = (changed ? planned.data : undefined) ?? usual.data;
  const shown = answer
    ? answerPlace(answer, forecast)
    : drawn && { ...drawn, times: forecast.times, ahead: forecast.ahead, usual: [] };
  const points = shown ? pointsOf(shown, shown, shown.usual) : [];
  const pick = (next: string[]) => {
    setPicked(next);
    setAsked(null);
    setTyped(null);
  };
  const error = usual.error ?? planned.error;
  const main = Object.keys(version.metrics)[0] ?? "";
  return (
    <div className="space-y-4">
      {version.warnings.length > 0 && <Warnings items={version.warnings} />}
      {blocked ? (
        <EmptyState icon={ChartSplineIcon} title={t`The values are hidden`}>
          <Trans>{blocked}. How good the forecasts are shows below.</Trans>
        </EmptyState>
      ) : (
        <Plot
          title={
            <>
              {key.length > 0 ? (
                <Trans>
                  The next {stepsSay(forecast.horizon, forecast.every)} for{" "}
                  <span className="font-mono text-[0.93em]">
                    {forecast.series.map((name, index) => `${name} ${key[index] || t`(empty)`}`).join(", ")}
                  </span>
                </Trans>
              ) : (
                <Trans>The next {stepsSay(forecast.horizon, forecast.every)}</Trans>
              )}
            </>
          }
          hint={hintOf(forecast, drawn !== undefined)}
          action={keys.length > 1 && <SeriesPicker keys={keys} value={key} onChange={pick} />}
        >
          {shown ? (
            <div className="space-y-6">
              <ForecastChart
                points={points}
                ahead={shown.ahead}
                every={forecast.every}
                starts={drawn ? forecast.windows.map(({ start }) => start) : []}
                level={forecast.level ?? undefined}
              />
              <ComingSteps
                every={forecast.every}
                gap={forecast.gap}
                points={points.slice(shown.ahead)}
                known={known}
                plans={typed ?? asked ?? plansOf(known)}
                onPlans={setTyped}
                onAsk={() => setAsked(typed)}
                onReset={() => {
                  setAsked(null);
                  setTyped(null);
                }}
                changed={shown.usual.length > 0}
                pending={usual.isFetching || planned.isFetching}
                planning={planning}
                {...(forecast.known.length ? { onPlan: () => setPlanning(true) } : {})}
              />
              {forecast.assumed.length > 0 && !planning && (
                <p className="text-xs text-muted-foreground">
                  <Trans>
                    Nobody has given values of <Name>{forecast.assumed.join(", ")}</Name> for these steps, so their last
                    season is repeated here.
                  </Trans>
                </p>
              )}
            </div>
          ) : (
            !error && <Loading rows={4} />
          )}
          {error && (
            <p className="pt-3 text-sm text-destructive-ink" role="alert">
              {errorText(error)}
            </p>
          )}
        </Plot>
      )}
      <ForecastScores
        forecast={forecast}
        main={training.metric || main}
        picked={key}
        onPick={pick}
        anySeries={!blocked}
      />
      {version.importance.length > 0 && <Importance items={version.importance as [string, number][]} />}
    </div>
  );
}

const hintOf = ({ windows, count }: Forecast, tested: boolean) =>
  [
    tested && windows.length > 0
      ? t`Between the thin lines, the past was forecast ${plural(windows.length, { one: "# time", other: "# times" })} from what was known before`
      : "",
    count > 1 ? t`One of ${plural(count, { one: "# series", other: "# series" })}` : "",
  ]
    .filter(Boolean)
    .join(". ");
