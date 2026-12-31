import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { ChevronRightIcon, TrophyIcon } from "lucide-react";
import { Fragment, useState } from "react";

import type { Candidate, Training } from "@/shared/api";
import { IconButton, StatusBadge } from "@/shared/kit";
import { duration, metric, spread } from "@/shared/lib/format";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { short } from "../model/search";
import { Better } from "./Better";
import { scaleOf, Strip } from "./Strip";

const NAMES: Record<string, string> = {
  linear: t`Linear model`,
  lasso: "Lasso",
  decision_tree: t`Decision tree`,
  random_forest: t`Random forest`,
  extra_trees: t`Extra trees`,
  lightgbm: "LightGBM",
  xgboost: "XGBoost",
  catboost: "CatBoost",
  svm: t`Support vector machine`,
  knn: t`Nearest neighbors`,
  neural_net: t`Neural network`,
  baseline: t`Baseline`,
  naive: t`Last value`,
  seasonal_naive: t`Last season`,
  croston: "Croston",
  ets: t`Exponential smoothing`,
  arima: "ARIMA",
  theta: "Theta",
  blend: t`Blend`,
  stack: t`Stack`,
};
export const candidateName = (name: string) => NAMES[name] ?? name;

/** What a version was chosen from. Every candidate was measured on the same rows. */
export function Leaderboard({ training, chosen }: { training: Training; chosen: number }) {
  const [open, setOpen] = useState("");
  const { metric: main, leaderboard, minimize } = training;
  const of = (entry: Candidate) => entry.metrics[main] ?? 0;
  const scale = scaleOf(leaderboard.flatMap((entry) => [of(entry), ...entry.folds.map((fold) => fold[main] ?? 0)]));
  const best = leaderboard[0];
  const parts = best?.folds.length ?? 1;
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Leaderboard</Trans>
        </CardTitle>
        <CardDescription>
          {plural(leaderboard.length, {
            one: "# candidate, measured on the same rows.",
            other: "# candidates, measured on the same rows.",
          })}{" "}
          {parts > 1 && t`Each was measured in ${parts} folds.`} <Better metric={main} minimize={minimize} />.{" "}
          <Trans>The version itself was then measured on rows that none of them saw, so its score can differ</Trans>
        </CardDescription>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-12 pl-5">
              <Trans>Rank</Trans>
            </TableHead>
            <TableHead>
              <Trans>Candidate</Trans>
            </TableHead>
            <TableHead className="text-right font-mono text-[0.8125rem]">{main}</TableHead>
            <TableHead className="hidden w-2/5 sm:table-cell">
              <span className="flex justify-between font-normal text-muted-foreground tabular-nums">
                <span>{metric(scale.low)}</span>
                <span>{metric(scale.high)}</span>
              </span>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Trials</Trans>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Time</Trans>
            </TableHead>
            <TableHead className="w-10" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {leaderboard.map((entry, index) => {
            const values = entry.folds.map((fold) => fold[main] ?? 0);
            const apart = spread(values);
            const shown = open === entry.name;
            return (
              <Fragment key={entry.name}>
                <TableRow className="h-14 cursor-pointer" onClick={() => setOpen(shown ? "" : entry.name)}>
                  <TableCell className="pl-5 font-bold tabular-nums">{index + 1}</TableCell>
                  <TableCell>
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-bold">{candidateName(entry.name)}</span>
                      {index === chosen && (
                        <StatusBadge tone="success">
                          <TrophyIcon /> <Trans>Chosen</Trans>
                        </StatusBadge>
                      )}
                    </span>
                    {entry.ensemble && (
                      <span className="block max-w-32 truncate text-xs text-muted-foreground sm:max-w-none">
                        {entry.members.map((member) => candidateName(member.name)).join(", ")}
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    <span className={cn(index === 0 && "font-bold")}>{metric(of(entry))}</span>
                    {apart !== null && <span className="text-muted-foreground"> ± {metric(apart, of(entry))}</span>}
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">
                    <Strip values={values} mean={of(entry)} strong={index === 0} {...scale} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{entry.trials}</TableCell>
                  <TableCell className="text-right whitespace-nowrap text-muted-foreground tabular-nums">
                    {duration(entry.seconds)}
                  </TableCell>
                  <TableCell className="pr-3">
                    <IconButton
                      label={
                        shown
                          ? t`Hide the details of ${candidateName(entry.name)}`
                          : t`Show the details of ${candidateName(entry.name)}`
                      }
                      aria-expanded={shown}
                    >
                      <ChevronRightIcon className={cn("transition-transform", shown && "rotate-90")} />
                    </IconButton>
                  </TableCell>
                </TableRow>
                {shown && <Details entry={entry} />}
              </Fragment>
            );
          })}
        </TableBody>
      </Table>
    </Card>
  );
}

const Details = ({ entry }: { entry: Candidate }) => (
  <TableRow className="hover:bg-transparent">
    <TableCell colSpan={7} className="space-y-4 px-5 py-4 whitespace-normal">
      <div className="flex flex-wrap gap-x-8 gap-y-3">
        {Object.entries(entry.metrics).map(([name, value]) => (
          <div key={name}>
            <div className="font-mono text-xs text-muted-foreground">{name}</div>
            <div className="font-bold tabular-nums">{metric(value)}</div>
          </div>
        ))}
      </div>
      {entry.members.map((member) => (
        <div key={member.name} className="text-sm">
          <span className="font-mono text-[0.8125rem]">{member.estimator}</span>
          <span className="block font-mono text-xs text-muted-foreground">
            {Object.entries(member.params)
              .map(([name, value]) => `${name}: ${short(value)}`)
              .join(", ") || t`as it comes`}
          </span>
        </div>
      ))}
    </TableCell>
  </TableRow>
);
