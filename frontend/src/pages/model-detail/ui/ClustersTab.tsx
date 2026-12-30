import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { ChartScatterIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { type Clustering, modelTrainingGetOptions, type Trial, type Version } from "@/shared/api";
import { EmptyState, Loaded } from "@/shared/kit";
import { metric, percent } from "@/shared/lib/format";
import { Lines, Plot, Warnings } from "@/widgets/evaluation-report";

import { triedOf } from "../model/clusters";
import { ClusterList } from "./ClusterList";
import { ClusterMap } from "./ClusterMap";
import { ClusterProfile } from "./ClusterProfile";
import { Silhouettes } from "./Silhouettes";

type Props = { node: string; version: Version };

/** The groups that the shown version found, and how well they are divided. */
export function ClustersTab({ node, version }: Props) {
  const { project, query } = useEnvironment();
  const training = useQuery(
    modelTrainingGetOptions({
      path: { project, node },
      query: { ...query, fingerprint: version.snapshot.fingerprint },
    }),
  );
  return (
    <Loaded query={training}>
      {({ clusters, trials }) =>
        clusters ? (
          <Found node={node} version={version} found={clusters} trials={trials} />
        ) : (
          <EmptyState icon={ChartScatterIcon} title={t`Version ${version.version} does not say what it found`}>
            <Trans>
              Only a train_clusters transform describes its clusters. This version comes from a function of the project.
            </Trans>
          </EmptyState>
        )
      }
    </Loaded>
  );
}

function Found({ node, version, found, trials }: Props & { found: Clustering; trials: Trial[] }) {
  /** The cluster that is singled out in every picture. */
  const [picked, setPicked] = useState<number | null>(null);
  const { clusters, traits, picture } = found;
  const tried = triedOf(trials);
  const best = tried.reduce<(typeof tried)[number] | undefined>(
    (top, item) => (!top || item.silhouette > top.silhouette ? item : top),
    undefined,
  );
  const average = version.metrics.silhouette ?? 0;
  return (
    <div className="space-y-4">
      {version.warnings.length > 0 && <Warnings items={version.warnings} />}
      <ClusterList node={node} version={version} found={found} picked={picked} onPick={setPicked} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Plot
          title={t`Map`}
          hint={t`Rows that are alike lie close together. It shows ${percent(picture.kept)} of the differences between them`}
        >
          <ClusterMap clusters={clusters} picture={picture} picked={picked} />
        </Plot>
        <Plot
          title={t`Silhouettes`}
          hint={t`How much closer rows are to their own cluster than to the next one. Left of zero, a row fits another one better`}
        >
          <Silhouettes clusters={clusters} average={average} picked={picked} />
        </Plot>
      </div>
      {traits.length > 0 && (
        <Plot
          title={t`Profile`}
          hint={t`The average of each feature, or how often it has a value. Colours say how far that is from the other clusters`}
        >
          <ClusterProfile clusters={clusters} traits={traits} picked={picked} />
        </Plot>
      )}
      {tried.length > 1 && best && (
        <Plot
          title={t`How many clusters`}
          hint={t`Each number was tried, and the one with the best silhouette was kept: ${best.clusters} clusters with ${metric(best.silhouette)}`}
        >
          <Lines
            curves={{ [t`Silhouette`]: tried.map((item) => [item.clusters, item.silhouette]) }}
            x={t`Clusters`}
            y={t`Silhouette`}
            mark={{ x: best.clusters, label: t`kept` }}
            dots
          />
        </Plot>
      )}
    </div>
  );
}
