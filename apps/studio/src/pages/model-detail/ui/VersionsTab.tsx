import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { CodeIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { CheckList } from "@/entities/run";
import type { Version } from "@/shared/api";
import { ActionButton, Ago, Facts, StatusBadge } from "@/shared/kit";
import { metric, shortHash } from "@/shared/lib/format";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { LearningCurve, MOST_LINES, Warnings } from "@/widgets/evaluation-report";

import { madeOf } from "../model/estimators";
import { short } from "../model/search";
import { NoteCard } from "./NoteCard";

export const broken = (version: Version) =>
  version.checks.some((check) => check.status === "failed" && check.severity === "error");

type Props = {
  node: string;
  versions: Version[];
  shown: Version;
  current: Version | undefined;
  compared: string[];
  onShow: (version: Version) => void;
  onCompare: (fingerprints: string[]) => void;
  onMove: (version: Version) => void;
  /** Show the code that trains the selected version. */
  onRead: () => void;
};

/** Every version of the model, and what is known about the one that is selected. */
export function VersionsTab(props: Props) {
  const { node, versions, shown, current, compared, onShow, onCompare, onMove, onRead } = props;
  const { allowed } = useEnvironment();
  const main = Object.keys(shown.metrics)[0] ?? "";
  const forward = (version: Version) => !current || Number(version.version) > Number(current.version);
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0 space-y-6">
        <Card className="overflow-hidden py-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10" aria-label={t`Compare`} />
                <TableHead>
                  <Trans>Version</Trans>
                </TableHead>
                <TableHead>
                  <Trans>Used in</Trans>
                </TableHead>
                <TableHead>
                  <Trans>Estimator</Trans>
                </TableHead>
                <TableHead className="text-right font-mono text-[0.8125rem]">{main}</TableHead>
                <TableHead>
                  <Trans>Trained</Trans>
                </TableHead>
                <TableHead className="w-28" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {versions.map((version) => {
                const id = version.snapshot.fingerprint;
                return (
                  <TableRow
                    key={id}
                    className={cn("h-14 cursor-pointer", version === shown && "on-main hover:bg-main")}
                    onClick={() => onShow(version)}
                  >
                    <TableCell onClick={(event) => event.stopPropagation()}>
                      <Checkbox
                        aria-label={t`Compare version ${version.version}`}
                        checked={compared.includes(id)}
                        onCheckedChange={(on) =>
                          onCompare(on ? [...compared, id].slice(-MOST_LINES) : compared.filter((item) => item !== id))
                        }
                      />
                    </TableCell>
                    <TableCell className="font-bold tabular-nums">{version.version}</TableCell>
                    <TableCell>
                      <span className="flex flex-wrap gap-1">
                        {version.environments.map((name) => (
                          <StatusBadge key={name} tone={name === "prod" ? "success" : "info"}>
                            <span className="font-mono">{name}</span>
                          </StatusBadge>
                        ))}
                        {broken(version) && (
                          <StatusBadge tone="destructive">
                            <Trans>Check failed</Trans>
                          </StatusBadge>
                        )}
                        {version.tags.map((tag) => (
                          <Badge key={tag} variant="secondary" className="font-normal">
                            {tag}
                          </Badge>
                        ))}
                      </span>
                    </TableCell>
                    <TableCell className="max-w-48 truncate text-muted-foreground" title={madeOf(version)}>
                      {madeOf(version)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{metric(version.metrics[main])}</TableCell>
                    <TableCell className="text-muted-foreground">
                      <Ago at={version.snapshot.built_at} />
                    </TableCell>
                    <TableCell className="text-right" onClick={(event) => event.stopPropagation()}>
                      {version === current ? (
                        <StatusBadge tone="neutral">
                          <Trans>Current</Trans>
                        </StatusBadge>
                      ) : (
                        <ActionButton
                          size="sm"
                          variant={forward(version) ? "outline" : "ghost"}
                          blocked={broken(version) ? t`It failed a check` : allowed("model:promote")}
                          onClick={() => onMove(version)}
                        >
                          {forward(version) ? t`Promote` : t`Roll back`}
                        </ActionButton>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Card>
        {shown.warnings.length > 0 && <Warnings items={shown.warnings} />}
        {shown.learning.length > 1 && (
          <LearningCurve stages={shown.learning} metric={main} minimize={shown.minimized.includes(main)} />
        )}
      </div>
      <div className="space-y-6">
        <Card className="gap-4 py-5">
          <CardHeader className="px-5">
            <CardTitle>
              <Trans>Version {shown.version}</Trans>
            </CardTitle>
            <CardDescription>
              <Trans>What it was trained from</Trans>
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 px-5">
            <Facts
              items={{
                [t`Training data`]: (
                  <span className="font-mono text-[0.8125rem]" title={shown.trained_on}>
                    {shown.trained_on.split("@")[0]}
                  </span>
                ),
                [t`Its fingerprint`]: (
                  <span className="font-mono text-[0.8125rem]">{shown.trained_on.split("@")[1]}</span>
                ),
                [t`Commit`]: (
                  <span className="font-mono text-[0.8125rem]">{shortHash(shown.snapshot.commit) || "–"}</span>
                ),
                [t`Lockfile`]: <span className="font-mono text-[0.8125rem]">{shown.lock || "–"}</span>,
                [t`Estimator`]: <span className="font-mono text-[0.8125rem]">{madeOf(shown)}</span>,
                ...Object.fromEntries(Object.entries(shown.params).map(([name, value]) => [name, short(value)])),
              }}
            />
            <div className="flex flex-wrap gap-1">
              {shown.features.map((feature) => (
                <Badge key={feature} variant="secondary" className="font-mono font-normal">
                  {feature}
                </Badge>
              ))}
            </div>
            {shown.estimators.length > 0 && (
              <Button variant="outline" size="sm" className="w-full" onClick={onRead}>
                <CodeIcon /> <Trans>Training code</Trans>
              </Button>
            )}
          </CardContent>
        </Card>
        <NoteCard key={shown.snapshot.fingerprint} node={node} version={shown} />
        {shown.checks.length > 0 && (
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>
                <Trans>Promotion gates</Trans>
              </CardTitle>
            </CardHeader>
            <CardContent className="px-5">
              <CheckList checks={shown.checks} />
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
