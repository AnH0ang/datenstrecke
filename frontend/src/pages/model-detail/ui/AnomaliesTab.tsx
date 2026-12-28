import { useQuery } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { modelTrainingGetOptions, type Version } from "@/shared/api";
import { Loaded } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Plot, type RowValues, short, Warnings } from "@/widgets/evaluation-report";

import { ScoreChart } from "./ScoreChart";
import { StrangestRows } from "./StrangestRows";

type Props = { node: string; version: Version; onTry: (values: RowValues) => void };

/** How strange the rows are that the shown version learned from, and which ones are the strangest. */
export function AnomaliesTab({ node, version, onTry }: Props) {
  const { project, query } = useEnvironment();
  const training = useQuery(
    modelTrainingGetOptions({
      path: { project, node },
      query: { ...query, fingerprint: version.snapshot.fingerprint },
    }),
  );
  return (
    <div className="space-y-4">
      {version.warnings.length > 0 && <Warnings items={version.warnings} />}
      <Loaded query={training} rows={3}>
        {/* A detector that a function of the project returns has scores, and nobody has counted them. */}
        {({ anomalies }) =>
          anomalies && (
            <Plot
              title="Scores"
              hint={`How unlike the others each row is, from 0 to 1. ${plural(anomalies.rows, "row")} above ${short(anomalies.limit)} ${anomalies.rows === 1 ? "is" : "are"} marked`}
            >
              <ScoreChart anomalies={anomalies} />
            </Plot>
          )
        }
      </Loaded>
      <StrangestRows node={node} version={version} edges={training.data?.anomalies?.edges ?? []} onTry={onTry} />
    </div>
  );
}
