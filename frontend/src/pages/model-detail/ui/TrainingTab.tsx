import { useQuery } from "@tanstack/react-query";
import { BrainCircuitIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { modelTrainingGetOptions, type Version } from "@/shared/api";
import { EmptyState, Loaded } from "@/shared/kit";
import { Classes } from "@/widgets/evaluation-report";

import { Folds } from "./Folds";
import { Leaderboard } from "./Leaderboard";
import { Search } from "./Search";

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
            <EmptyState icon={BrainCircuitIcon} title={`Version ${version.version} had nothing to choose from`}>
              Compare algorithms with a train_auto transform, search for parameters, or measure the model in folds.
            </EmptyState>
          );
        return (
          <div className="space-y-6">
            {chosen && <Leaderboard training={found} />}
            {trials.length > 0 && <Search training={found} />}
            {folds.length > 1 && <Folds training={found} />}
            {classes.length > 0 && <Classes classes={classes} />}
          </div>
        );
      }}
    </Loaded>
  );
}
