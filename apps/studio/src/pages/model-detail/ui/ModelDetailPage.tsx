import { t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { cn } from "cn";
import { BrainCircuitIcon, ExternalLinkIcon, WorkflowIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { AgeBadge, TrustBadge } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { useInstanceAllowed } from "@/entities/session";
import { BuildButton } from "@/features/build-start";
import {
  errorText,
  type ModelGetOutput,
  modelGetOptions,
  modelPointerMoveMutation,
  nodeGetOptions,
  nodeListQueryKey,
  type Version,
} from "@/shared/api";
import { Confirm, EmptyState, Loaded, Name, Page, PageHeader, popAt, StatusBadge } from "@/shared/kit";
import { count, metric, moment } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
import { DeprecatedNote, LabelsCard } from "@/widgets/dataset-labels";
import type { RowValues } from "@/widgets/evaluation-report";

import { figuresOf, FOUND, hasTab, purposeOf, tabOf, validationHint } from "../model/found";
import { AnomaliesTab } from "./AnomaliesTab";
import { CardTab } from "./CardTab";
import { ClustersTab } from "./ClustersTab";
import { CompareModels } from "./CompareModels";
import { CompareTab } from "./CompareTab";
import { DriftTab } from "./DriftTab";
import { EvaluationTab } from "./EvaluationTab";
import { FileScoreCard } from "./FileScoreCard";
import { ForecastTab } from "./ForecastTab";
import { QualityTab } from "./QualityTab";
import { TogetherCard } from "./TogetherCard";
import { TrainingCode } from "./TrainingCode";
import { TrainingTab } from "./TrainingTab";
import { TreesTab } from "./TreesTab";
import { broken, VersionsTab } from "./VersionsTab";
import { WhatIfTab } from "./WhatIfTab";

export function ModelDetailPage() {
  const { node = "" } = useParams({ strict: false }) as { node?: string };
  const { project, query } = useEnvironment();
  const model = useQuery(modelGetOptions({ path: { project, node }, query }));
  return (
    <Page>
      <Loaded query={model}>
        {({ versions, card }) =>
          versions.length ? (
            <Detail node={node} versions={versions} card={card} />
          ) : (
            <>
              <PageHeader title={<span className="font-mono">{node}</span>} />
              <EmptyState
                icon={BrainCircuitIcon}
                title={t`Not trained yet`}
                action={<BuildButton targets={[node]} label={t`Train`} />}
              >
                <Trans>The first build trains version 1 and registers it in MLflow.</Trans>
              </EmptyState>
            </>
          )
        }
      </Loaded>
    </Page>
  );
}

type DetailProps = { node: string; versions: Version[]; card: ModelGetOutput["card"] };

function Detail({ node, versions, card }: DetailProps) {
  const { project, env, path, query } = useEnvironment();
  const instance = useInstanceAllowed();
  const client = useQueryClient();
  const state = useQuery(nodeGetOptions({ path: { project, node }, query })).data?.state;
  const current = versions.find((version) => version.environments.includes(env));
  const [picked, setPicked] = useState<string | null>(null);
  const [compared, setCompared] = useState<string[]>([]);
  const [moving, setMoving] = useState<Version | null>(null);
  const [reading, setReading] = useState(false);
  const [chosen, setTab] = useState<string | null>(null);
  /** The row that the what-if form starts with. Without one it is a usual row. */
  const [start, setStart] = useState<RowValues | null>(null);
  const shown = versions.find((version) => version.snapshot.fingerprint === picked) ?? current ?? versions[0];
  const move = useMutation({
    ...modelPointerMoveMutation(),
    onSuccess: async () => {
      toast.success(t`Version ${moving?.version ?? ""} is now current in ${env}`, {
        description: t`Scoring uses it from its next build on.`,
      });
      setMoving(null);
      await Promise.all([
        client.invalidateQueries({ queryKey: modelGetOptions({ path: { project, node }, query }).queryKey }),
        client.invalidateQueries({ queryKey: nodeListQueryKey({ path, query }) }),
        client.invalidateQueries({ queryKey: ["check", project] }),
      ]);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  if (!shown) return null;
  const main = Object.keys(shown.metrics)[0] ?? "";
  /** The name of the tab with what a model without a target found, or how its series go on. */
  const found = FOUND[shown.task];
  const tab = tabOf(chosen, shown.task);
  const has = (name: string) => hasTab(name, shown.task);
  const forward = (version: Version) => !current || Number(version.version) > Number(current.version);
  const evaluation = shown.evaluations[0];
  const picks = versions.filter((version) => compared.includes(version.snapshot.fingerprint));
  const show = (version: Version) => {
    setPicked(version.snapshot.fingerprint);
    setStart(null);
  };
  const trying = (values: RowValues) => {
    setStart(values);
    setTab("what-if");
  };
  return (
    <>
      <PageHeader
        title={<span className="font-mono">{node}</span>}
        badges={
          <>
            {current ? (
              <StatusBadge tone="success">{t`${env}: version ${current.version}`}</StatusBadge>
            ) : (
              <StatusBadge tone="neutral">{t`No version in ${env}`}</StatusBadge>
            )}
            <TrustBadge trust={state?.trust ?? ""} />
            {state && <AgeBadge state={state} />}
          </>
        }
        description={
          !shown.target ? (
            purposeOf(shown)
          ) : shown.task === "forecasting" ? (
            shown.features.length > 1 ? (
              <Trans>
                Forecasts <Name>{shown.target}</Name> from its past and{" "}
                <Plural value={shown.features.length - 1} one="# other column" other="# other columns" />.
              </Trans>
            ) : (
              <Trans>
                Forecasts <Name>{shown.target}</Name> from its past.
              </Trans>
            )
          ) : (
            <>
              <Trans>
                Predicts <Name>{shown.target}</Name> from{" "}
                <Plural value={shown.features.length} one="# feature" other="# features" />.
              </Trans>{" "}
              {shown.task === "classification" ? t`A classifier.` : t`A regressor.`}
            </>
          )
        }
        actions={
          <>
            {!instance("model:read") && (
              <Button variant="outline" asChild>
                <a href={`/mlflow/#/experiments?workspace=${project}`} target="_blank" rel="noreferrer">
                  <ExternalLinkIcon /> <Trans>Open in MLflow</Trans>
                </a>
              </Button>
            )}
            <Button variant="outline" asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env, node }}>
                <WorkflowIcon /> <Trans>Open in flow</Trans>
              </Link>
            </Button>
            <BuildButton targets={[node]} label={t`Retrain`} />
          </>
        }
      />
      {state && <DeprecatedNote state={state} />}
      <div data-guide="model-figures" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ...(!shown.target
            ? figuresOf(shown)
            : [
                [t`${main}, validation`, metric(shown.metrics[main]), validationHint(main, shown)],
                evaluation
                  ? [
                      `${main}, ${evaluation.node}`,
                      metric(evaluation.metrics[main]),
                      evaluation.recorded
                        ? t`On predictions from before the truth was known`
                        : t`On the held-out rows of the flow`,
                    ]
                  : [t`Evaluation`, "–", t`Add an evaluate transform to measure it`],
              ]),
          [
            t`Checks`,
            shown.checks.length
              ? t`${shown.checks.filter((check) => check.status === "passed").length} of ${shown.checks.length}`
              : t({ message: "None", context: "checks" }),
            broken(shown)
              ? t`This version cannot be promoted`
              : shown.checks.length
                ? t`passed`
                : t`Add one to guard a promotion`,
          ],
          [t`Versions`, count(versions.length), t`Last trained ${moment(versions[0]?.snapshot.built_at ?? "")}`],
        ].map(([title, value, hint], index) => (
          <Card key={title} className={cn("on-bright gap-1 px-5 py-4", popAt(index))}>
            <span className="text-sm wrap-anywhere text-muted-foreground">{title}</span>
            <span className="text-3xl font-extrabold tracking-tight tabular-nums">{value}</span>
            <span className="text-xs text-muted-foreground">{hint}</span>
          </Card>
        ))}
      </div>
      <Tabs value={tab} onValueChange={setTab} className="gap-6">
        <TabsList
          data-guide="model-tabs"
          variant="line"
          className="max-w-full justify-start overflow-x-auto overflow-y-hidden"
        >
          {found && <TabsTrigger value="found">{found}</TabsTrigger>}
          <TabsTrigger value="versions">
            <Trans>Versions</Trans>
          </TabsTrigger>
          {has("training") && (
            <TabsTrigger value="training">
              <Trans>Training</Trans>
            </TabsTrigger>
          )}
          {has("evaluation") && (
            <TabsTrigger value="evaluation">
              <Trans>Evaluation</Trans>
            </TabsTrigger>
          )}
          {has("explanations") && (
            <TabsTrigger value="explanations">
              <Trans>Explanations</Trans>
            </TabsTrigger>
          )}
          {has("what-if") && (
            <TabsTrigger value="what-if">
              <Trans>What if</Trans>
            </TabsTrigger>
          )}
          {shown.trees > 0 && (
            <TabsTrigger value="trees">
              <Trans>Trees</Trans>
            </TabsTrigger>
          )}
          <TabsTrigger value="compare">
            <Trans>Compare</Trans>{" "}
            {picks.length > 1 && <span className="text-xs text-muted-foreground">{picks.length}</span>}
          </TabsTrigger>
          {/* Without a target, nothing says later whether the model was right. */}
          {has("quality") && (
            <TabsTrigger value="quality">
              <Trans>Quality</Trans>
            </TabsTrigger>
          )}
          {has("drift") && (
            <TabsTrigger value="drift">
              <Trans>Drift</Trans>
            </TabsTrigger>
          )}
          <TabsTrigger value="card">
            <Trans>Card</Trans>
          </TabsTrigger>
        </TabsList>
        <TabsContent value="found">
          {shown.task === "forecasting" ? (
            <ForecastTab key={shown.snapshot.fingerprint} node={node} version={shown} />
          ) : shown.task === "clustering" ? (
            <ClustersTab key={shown.snapshot.fingerprint} node={node} version={shown} />
          ) : (
            <AnomaliesTab key={shown.snapshot.fingerprint} node={node} version={shown} onTry={trying} />
          )}
        </TabsContent>
        <TabsContent value="versions">
          <VersionsTab
            node={node}
            versions={versions}
            shown={shown}
            current={current}
            compared={compared}
            onShow={show}
            onCompare={setCompared}
            onMove={setMoving}
            onRead={() => setReading(true)}
          />
        </TabsContent>
        <TabsContent value="training">
          <TrainingTab node={node} version={shown} />
        </TabsContent>
        <TabsContent value="evaluation">
          <EvaluationTab key={shown.snapshot.fingerprint} node={node} version={shown} part="measured" onTry={trying} />
        </TabsContent>
        <TabsContent value="explanations" className="space-y-4">
          <EvaluationTab key={shown.snapshot.fingerprint} node={node} version={shown} part="explained" onTry={trying} />
          <TogetherCard key={`${shown.snapshot.fingerprint} pair`} node={node} version={shown} />
        </TabsContent>
        <TabsContent value="what-if" className="space-y-6">
          <WhatIfTab
            key={`${shown.snapshot.fingerprint} ${JSON.stringify(start)}`}
            node={node}
            version={shown}
            start={start}
          />
          <FileScoreCard key={shown.snapshot.fingerprint} node={node} version={shown} />
        </TabsContent>
        <TabsContent value="trees">
          <TreesTab key={shown.snapshot.fingerprint} node={node} version={shown} />
        </TabsContent>
        <TabsContent value="compare" className="space-y-6">
          {(picks.length > 1 || !shown.evaluations.length) && <CompareTab versions={picks} />}
          <CompareModels key={shown.snapshot.fingerprint} node={node} version={shown} versions={picks} />
        </TabsContent>
        <TabsContent value="quality">
          <QualityTab node={node} main={main} />
        </TabsContent>
        <TabsContent value="drift">
          <DriftTab node={node} />
        </TabsContent>
        <TabsContent value="card" className="space-y-6">
          {state && <LabelsCard state={state} />}
          <CardTab node={node} version={shown} card={card} />
        </TabsContent>
      </Tabs>
      <TrainingCode key={shown.version} node={node} version={shown} open={reading} onOpenChange={setReading} />
      <Confirm
        open={moving !== null}
        onOpenChange={() => setMoving(null)}
        title={
          moving && forward(moving)
            ? t`Promote version ${moving.version} in ${env}?`
            : t`Roll back to version ${moving?.version ?? ""} in ${env}?`
        }
        description={t`It replaces version ${current?.version ?? "–"}. What is scored with ${node} becomes stale and uses it from its next build on. Nothing is trained again.`}
        action={moving && forward(moving) ? t`Promote` : t`Roll back`}
        disabled={move.isPending}
        onConfirm={() =>
          moving && move.mutate({ path: { project, node }, query, body: { fingerprint: moving.snapshot.fingerprint } })
        }
      />
    </>
  );
}
