import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { BrainCircuitIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { modelTrainingGetOptions, type Training, type Version } from "@/shared/api";
import { EmptyState, Loaded } from "@/shared/kit";
import { Classes } from "@/widgets/evaluation-report";

import { Folds } from "./Folds";
import { Leaderboard } from "./Leaderboard";
import { Search } from "./Search";

/** Which candidate became the version. A forecast can be chosen by hand, although a simple way was better. */
const chosenOf = ({ leaderboard, forecast }: Training, { estimators }: Version): number =>
  forecast
    ? leaderboard.findIndex(({ members }) => members.map(({ estimator }) => estimator).join() === estimators.join())
    : 0;

/** How the shown version came about: what it was chosen from, what the search tried, and how it did per fold. */
export function TrainingTab({ node, version }: { node: string; version: Version }) {
  const { project, query } = useEnvironment();
  const training = useQuery(
    modelTrainingGetOptions({
      path: { project, node },
      query: { ...query, fingerprint: version.snapshot.fingerprint },
    }),
  );
  return (
    <Loaded query={training}>
      {(found) => {
        const { folds, leaderboard, trials, classes } = found;
        const chosen = leaderboard.length > 1;
        if (!chosen && !trials.length && folds.length < 2 && !classes.length)
          return (
            <EmptyState icon={BrainCircuitIcon} title={t`Version ${version.version} had nothing to choose from`}>
              <Trans>
                Compare algorithms with a train_auto transform, search for parameters, or measure the model in folds.
              </Trans>
            </EmptyState>
          );
        return (
          <div className="space-y-6">
            {chosen && <Leaderboard training={found} chosen={chosenOf(found, version)} />}
            {trials.length > 0 && <Search training={found} />}
            {/* The backtests of a forecast stand on its own page, each with its time. */}
            {folds.length > 1 && !found.forecast && <Folds training={found} />}
            {classes.length > 0 && <Classes classes={classes} />}
          </div>
        );
      }}
    </Loaded>
  );
}
