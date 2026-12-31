import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { BrainCircuitIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { evaluationGetOptions, type Version } from "@/shared/api";
import { Ago, EmptyState, Loaded } from "@/shared/kit";
import { metric } from "@/shared/lib/format";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import {
  DependencePlot,
  Effects,
  EvaluationReport,
  Importance,
  Losses,
  type Report,
  reportRead,
  type RowValues,
} from "@/widgets/evaluation-report";

import { ThresholdApply } from "./ThresholdApply";

type Props = {
  node: string;
  version: Version;
  /** `measured` is how good it is, and `explained` is why it says what it says. */
  part: "measured" | "explained";
  onTry: (values: RowValues) => void;
};

const Explained = ({ report, version }: { report: Report; version: Version }) => (
  <div className="grid gap-4 md:grid-cols-2">
    {report.losses.length > 0 && <Losses report={report} />}
    {version.importance.length > 0 && <Importance items={version.importance as [string, number][]} />}
    {report.effects.length > 0 && (
      <div className="md:col-span-2">
        <Effects report={report} />
      </div>
    )}
    {report.dependence.length > 0 && (
      <div className="md:col-span-2">
        <DependencePlot report={report} />
      </div>
    )}
  </div>
);

/** What an evaluate transform found out about the version that is selected. */
export function EvaluationTab({ node, version, part, onTry }: Props) {
  const { project, query } = useEnvironment();
  const [picked, setPicked] = useState<string | null>(null);
  const chosen = version.evaluations.find((item) => item.fingerprint === picked) ?? version.evaluations[0];
  const path = { project, node: chosen?.node ?? "", fingerprint: chosen?.fingerprint ?? "" };
  const found = useQuery({
    ...evaluationGetOptions({ path, query }),
    enabled: chosen !== undefined,
    staleTime: Number.POSITIVE_INFINITY,
  });
  if (!chosen) {
    return (
      <div className="space-y-4">
        <EmptyState icon={BrainCircuitIcon} title={t`Version ${version.version} has no evaluation`}>
          <Trans>Add an evaluate transform that reads this model, and build the evaluation that it writes.</Trans>
        </EmptyState>
        {part === "explained" && version.importance.length > 0 && (
          <Importance items={version.importance as [string, number][]} />
        )}
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <Card className="gap-4 py-5">
        <CardHeader className="px-5">
          <CardTitle className="font-mono text-[0.9375rem]">{chosen.node}</CardTitle>
          <CardDescription>
            <Trans>Version {version.version}, measured</Trans> <Ago at={chosen.built_at} />
          </CardDescription>
          {version.evaluations.length > 1 && (
            <CardAction>
              <Select value={chosen.fingerprint} onValueChange={setPicked}>
                <SelectTrigger size="sm" aria-label={t`Evaluation`} className="font-mono text-[0.8125rem]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {version.evaluations.map((item) => (
                    <SelectItem key={item.fingerprint} value={item.fingerprint} className="font-mono text-[0.8125rem]">
                      {item.node} · {item.fingerprint.slice(0, 6)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </CardAction>
          )}
        </CardHeader>
        {part === "measured" && (
          <CardContent className="flex flex-wrap gap-x-8 gap-y-3 px-5">
            {Object.entries(chosen.metrics).map(([name, value]) => (
              <div key={name}>
                <div className="font-mono text-xs text-muted-foreground">{name}</div>
                <div className="text-lg font-bold tabular-nums">{metric(value)}</div>
              </div>
            ))}
          </CardContent>
        )}
      </Card>
      <Loaded query={found}>
        {(evaluation) => {
          const report = reportRead(evaluation.report);
          if (part === "measured") {
            return (
              <EvaluationReport
                key={chosen.fingerprint}
                node={chosen.node}
                fingerprint={chosen.fingerprint}
                report={report}
                metrics={chosen.metrics}
                thresholdAction={(threshold) => <ThresholdApply model={node} threshold={threshold} />}
                onTry={onTry}
              />
            );
          }
          return report.losses.length || version.importance.length ? (
            <Explained key={chosen.fingerprint} report={report} version={version} />
          ) : (
            <EmptyState icon={BrainCircuitIcon} title={t`Not explained yet`}>
              <Trans>
                This evaluation was built without explanations. Set `explain` on the evaluate transform to true, and
                build it again.
              </Trans>
            </EmptyState>
          );
        }}
      </Loaded>
    </div>
  );
}
