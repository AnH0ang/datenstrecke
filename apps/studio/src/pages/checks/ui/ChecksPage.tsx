import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@datenstrecke/ui/components/chart";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CircleCheckBigIcon } from "lucide-react";
import { useState } from "react";
import { Line, LineChart, XAxis, YAxis } from "recharts";

import { useEnvironment } from "@/entities/environment";
import { CheckBadge } from "@/entities/run";
import { checkListOptions, type CheckResult } from "@/shared/api";
import { Ago, Combobox, EmptyState, Hint, Loaded, Name, Page, PageHeader } from "@/shared/kit";
import { metric, moment, plural } from "@/shared/lib/format";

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
        title="Checks"
        description={
          <>
            Every check in <Name>{env}</Name> with its current result. Failing checks come first. A check belongs to a
            dataset and is edited there.
          </>
        }
      />
      <Loaded query={checks}>
        {({ current, history }) => {
          if (!current.length && !history.length) {
            return (
              <EmptyState icon={CircleCheckBigIcon} title="No check has run yet">
                Add checks to datasets in the flow. They must pass before a new snapshot becomes current.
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
          const series = [...past].filter(
            ([, items]) =>
              items.filter((item) => item.value !== null).length > 1 &&
              ["metric", "drift", "row_count", "freshness"].includes(items[0]?.type ?? ""),
          );
          return (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <ToggleGroup
                  type="single"
                  variant="outline"
                  value={state}
                  onValueChange={(value) => value && setState(value)}
                >
                  <ToggleGroupItem value="all">All {current.length}</ToggleGroupItem>
                  <ToggleGroupItem value="failing">Failing {failing}</ToggleGroupItem>
                  <ToggleGroupItem value="passed">Passed {passed}</ToggleGroupItem>
                </ToggleGroup>
                <Combobox
                  className="w-52"
                  value={node}
                  onChange={setNode}
                  options={[...new Set(current.map((check) => check.node))].map((name) => ({ value: name }))}
                  placeholder="Any dataset"
                />
                <Select value={days} onValueChange={setDays}>
                  <SelectTrigger className="ml-auto w-36" aria-label="Time range">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="7">Last 7 days</SelectItem>
                    <SelectItem value="30">Last 30 days</SelectItem>
                    <SelectItem value="90">Last 90 days</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <Card className="overflow-hidden py-0">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Check</TableHead>
                      <TableHead>Dataset</TableHead>
                      <TableHead>Result</TableHead>
                      <TableHead>History</TableHead>
                      <TableHead>Last run</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {shown.map((check) => (
                      <TableRow key={`${idOf(check)}-${check.index}`} className="h-14">
                        <TableCell className="max-w-80">
                          <div className="truncate font-mono text-[13px]">{check.label}</div>
                          {check.detail && <div className="truncate text-xs text-muted-foreground">{check.detail}</div>}
                        </TableCell>
                        <TableCell>
                          <Link
                            to="/projects/$project"
                            params={{ project }}
                            search={{ env, node: check.node, tab: "checks" }}
                            className="font-mono text-[13px] hover:underline"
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
                                text={`${moment(item.created_at)}: ${item.status}${item.detail ? `, ${item.detail}` : ""}`}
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
                {!shown.length && <p className="py-12 text-center text-sm text-muted-foreground">Nothing matches</p>}
              </Card>
              {series.length > 0 && (
                <section className="space-y-4">
                  <h2 className="text-lg font-bold">Measured over time</h2>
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

function Series({ items }: { items: CheckResult[] }) {
  const last = items.at(-1);
  const config = { value: { label: last?.type ?? "Value", color: "var(--chart-2)" } } satisfies ChartConfig;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardDescription className="truncate font-mono text-xs">{last?.node}</CardDescription>
        <CardTitle className="truncate font-mono text-[13px]">{last?.label}</CardTitle>
      </CardHeader>
      <CardContent className="px-5">
        <div className="mb-2 text-2xl font-bold tabular-nums">{metric(last?.value)}</div>
        <ChartContainer config={config} className="aspect-auto h-20 w-full">
          <LineChart data={items.map((item) => ({ at: moment(item.created_at), value: item.value }))}>
            <XAxis dataKey="at" hide />
            <YAxis hide domain={["auto", "auto"]} />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Line dataKey="value" stroke="var(--color-value)" strokeWidth={3} dot={false} isAnimationActive={false} />
          </LineChart>
        </ChartContainer>
        <p className="pt-2 text-xs text-muted-foreground">{plural(items.length, "result")}</p>
      </CardContent>
    </Card>
  );
}
