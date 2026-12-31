import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CircleCheckBigIcon } from "lucide-react";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { CheckBadge, CheckChart, isMeasured, valueText } from "@/entities/run";
import { checkListOptions, type CheckMeasure, type CheckResult } from "@/shared/api";
import { word } from "@/shared/i18n";
import { Ago, Combobox, EmptyState, Hint, Loaded, Name, Page, PageHeader } from "@/shared/kit";
import { moment } from "@/shared/lib/format";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

const RANK: Record<string, number> = { failed: 0, waiting: 1, passed: 2 };
const TONE: Record<string, string> = { passed: "bg-success", failed: "bg-destructive", waiting: "bg-warning" };
const idOf = (check: CheckResult) => `${check.node}|${check.label}`;
const stateOf = (check: CheckResult) =>
  check.status === "failed" && check.severity === "warn" ? "warned" : check.status;

export function ChecksPage() {
  const { path, query, project, env } = useEnvironment();
  const [days, setDays] = useState("30");
  const [node, setNode] = useState("");
  const [state, setState] = useState("all");
  const checks = useQuery(checkListOptions({ path, query: { ...query, days: Number(days) } }));
  return (
    <Page>
      <PageHeader
        title={t`Checks`}
        description={
          <Trans>
            Every check in <Name>{env}</Name> with its current result. Failing checks come first. A check belongs to a
            dataset and is edited there.
          </Trans>
        }
      />
      <Loaded query={checks}>
        {({ current, history }) => {
          if (!current.length && !history.length) {
            return (
              <EmptyState icon={CircleCheckBigIcon} title={t`No check has run yet`}>
                <Trans>Add checks to datasets in the flow. They must pass before a new snapshot becomes current.</Trans>
              </EmptyState>
            );
          }
          const past = Map.groupBy(history, idOf);
          const shown = current
            .filter(
              (check) =>
                (!node || check.node === node) &&
                (state === "all" || (state === "failing" ? check.status !== "passed" : check.status === "passed")),
            )
            .toSorted((a, b) => (RANK[a.status] ?? 3) - (RANK[b.status] ?? 3) || a.node.localeCompare(b.node));
          const failing = current.filter((check) => check.status === "failed").length;
          const passed = current.filter((check) => check.status === "passed").length;
          const series = [...past].filter(([, items]) => isMeasured(items));
          return (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <ToggleGroup
                  type="single"
                  variant="outline"
                  value={state}
                  onValueChange={(value) => value && setState(value)}
                >
                  <ToggleGroupItem value="all">
                    <Trans>All {current.length}</Trans>
                  </ToggleGroupItem>
                  <ToggleGroupItem value="failing">
                    <Trans>Failing {failing}</Trans>
                  </ToggleGroupItem>
                  <ToggleGroupItem value="passed">
                    <Trans>Passed {passed}</Trans>
                  </ToggleGroupItem>
                </ToggleGroup>
                <Combobox
                  className="w-52"
                  value={node}
                  onChange={setNode}
                  options={[...new Set(current.map((check) => check.node))].map((name) => ({ value: name }))}
                  placeholder={t`Any dataset`}
                />
                <Select value={days} onValueChange={setDays}>
                  <SelectTrigger className="ml-auto w-40" aria-label={t`Time range`}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="7">
                      <Trans>Last 7 days</Trans>
                    </SelectItem>
                    <SelectItem value="30">
                      <Trans>Last 30 days</Trans>
                    </SelectItem>
                    <SelectItem value="90">
                      <Trans>Last 90 days</Trans>
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <Card data-guide="checks" className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>
                        <Trans>Check</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Dataset</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Result</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>History</Trans>
                      </TableHead>
                      <TableHead>
                        <Trans>Last run</Trans>
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {shown.map((check) => (
                      <TableRow key={`${idOf(check)}-${check.index}`} className="h-14">
                        <TableCell className="max-w-80">
                          <div className="truncate font-mono text-[0.8125rem]">{check.label}</div>
                          {check.detail && <div className="truncate text-xs text-muted-foreground">{check.detail}</div>}
                        </TableCell>
                        <TableCell>
                          <Link
                            to="/projects/$project"
                            params={{ project }}
                            search={{ env, node: check.node, tab: "checks" }}
                            className="font-mono text-[0.8125rem] hover:underline"
                          >
                            {check.node}
                          </Link>
                        </TableCell>
                        <TableCell>
                          <CheckBadge status={stateOf(check)} />
                        </TableCell>
                        <TableCell>
                          <div className="flex gap-0.5">
                            {(past.get(idOf(check)) ?? []).slice(-20).map((item) => (
                              <Hint
                                key={`${item.created_at}-${item.run ?? ""}`}
                                text={`${moment(item.created_at)}: ${word(item.status)}${item.detail ? `, ${item.detail}` : ""}`}
                              >
                                <span
                                  className={`h-5 w-2 rounded-xs border-[1.5px] ${item.status === "failed" && item.severity === "warn" ? "bg-warning" : (TONE[item.status] ?? "")}`}
                                />
                              </Hint>
                            ))}
                          </div>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {check.run ? (
                            <Link
                              to="/projects/$project/runs/$run"
                              params={{ project, run: check.run }}
                              search={{ env }}
                              className="hover:underline"
                            >
                              <Ago at={check.created_at} />
                            </Link>
                          ) : (
                            <Ago at={check.created_at} />
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                {!shown.length && (
                  <p className="py-12 text-center text-sm text-muted-foreground">
                    <Trans>Nothing matches</Trans>
                  </p>
                )}
              </Card>
              {series.length > 0 && (
                <section className="space-y-4">
                  <h2 className="text-lg font-extrabold tracking-tight">
                    <Trans>Measured over time</Trans>
                  </h2>
                  <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                    {series.map(([id, items]) => (
                      <Series key={id} items={items} />
                    ))}
                  </div>
                </section>
              )}
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}

function Series({ items }: { items: CheckMeasure[] }) {
  const last = items.at(-1);
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardDescription className="truncate font-mono text-xs">{last?.node}</CardDescription>
        <CardTitle className="truncate font-mono text-[0.9375rem]">{last?.label}</CardTitle>
      </CardHeader>
      <CardContent className="px-5">
        <div className="mb-2 text-2xl font-bold tabular-nums">{valueText(last)}</div>
        <CheckChart results={items} />
        <p className="pt-1 text-xs text-muted-foreground">
          {plural(items.length, { one: "# result", other: "# results" })}
        </p>
      </CardContent>
    </Card>
  );
}
