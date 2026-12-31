import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useLocation, useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import { ChartColumnIcon, HistoryIcon, LinkIcon, PlayIcon, Table2Icon } from "lucide-react";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { queryRun } from "@/shared/api";
import { ActionButton, Name, Page, PageHeader, Problem } from "@/shared/kit";
import { rowsRead } from "@/shared/lib/arrow";
import { shortcutKeys, useCommands } from "@/shared/lib/commands";
import { count } from "@/shared/lib/format";
import { useStored } from "@/shared/lib/storage";
import { Button } from "@datenstrecke/ui/components/button";
import { Card } from "@datenstrecke/ui/components/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Kbd } from "@datenstrecke/ui/components/kbd";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { ChartBuilder, type ChartSpec, specMissing, specResult, specTitle } from "@/widgets/chart-builder";
import { CodeEditor } from "@/widgets/code-editor";
import { DataTable } from "@/widgets/data-table";
import { AddToReport } from "@/widgets/report-add";

import { queryLink, queryLinkRead } from "../model/link";
import type { QuerySearch } from "../model/search";
import { FlowAdd } from "./FlowAdd";
import { ResultMenu } from "./ResultMenu";
import { type Source, TableList, useSources } from "./TableList";

const ROWS = 1_000;
const KEPT = 20;
const startOf = (name: string) => `SELECT *\nFROM ${name}\nLIMIT 100\n`;

/** One SELECT over all datasets of the environment. It changes nothing, and nothing depends on it. */
export function QueryPage() {
  const { project, env, path, query, allowed } = useEnvironment();
  const start = useSearch({ strict: false }) as QuerySearch;
  const { hash, state } = useLocation();
  const navigate = useNavigate();
  const [text, store] = useStored(`query:${project}`, "");
  // The keys for running can come before the page has drawn the last letter.
  const newest = useRef(text);
  const setText = (next: string) => {
    newest.current = next;
    store(next);
  };
  const [recent, setRecent] = useStored<string[]>(`queries:${project}`, []);
  const [asked, setAsked] = useState<{ query: string; at: number } | null>(null);
  const [view, setView] = useState("table");
  const [chart, setChart] = useState<ChartSpec | null>(null);
  const keep = (query: string) => setRecent([query, ...recent.filter((item) => item !== query)].slice(0, KEPT));
  const sources = useSources();
  const blocked = allowed("dataset:preview");

  /** Whether the query in the editor came with the address, and nobody has run it yet. */
  const [linked, setLinked] = useState(false);

  useEffect(() => {
    if (!start.dataset && !start.query && !hash) return;
    const given = hash ? queryLinkRead(hash) : start;
    if (given) {
      const { dataset = "", query: wanted = startOf(dataset), chart: drawn } = given;
      // What was in the editor is not lost.
      if (text.trim() && text !== wanted) keep(text);
      setText(wanted);
      setLinked(given.query !== undefined);
      if (given.query) {
        setChart(drawn ?? null);
        setView(drawn ? "chart" : "table");
        // Somebody who opens a query of a report wants its result.
        setAsked(state.run ? { query: given.query, at: Date.now() } : null);
      }
    } else toast.error(t`The link is not complete, so its query cannot be read. Ask for it again`);
    // The address has done its part, and a reload keeps what was typed since.
    void navigate({ to: ".", search: { env }, hash: "", state: {}, replace: true });
    // oxlint-disable-next-line react/exhaustive-deps
  }, [start.dataset, start.query, hash]);

  const { data, error, isFetching } = useQuery({
    queryKey: ["query", project, env, asked],
    queryFn: async ({ signal }) => {
      const body = { query: asked?.query ?? "", rows: ROWS };
      return rowsRead<{ total: number }>(
        await queryRun({ path, query, body, signal, parseAs: "blob", throwOnError: true }),
      );
    },
    enabled: asked !== null && !blocked,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    retry: false,
  });
  const run = () => {
    const written = newest.current;
    if (!written.trim() || blocked) return;
    setAsked({ query: written, at: Date.now() });
    keep(written);
  };
  const share = async () => {
    const page = `${window.location.origin}${window.location.pathname}?${new URLSearchParams({ env })}`;
    const link = queryLink(page, newest.current, view === "chart" && fits ? fits : undefined);
    if (!link) return void toast.error(t`The query is too long for a link. Add it to a report to share it`);
    try {
      await navigator.clipboard.writeText(link);
    } catch {
      return void toast.error(t`The browser did not allow the copy`, { description: link });
    }
    toast.success(t`Link copied`, { description: t`It opens this query for everybody who has access to the project` });
  };
  useCommands([
    { id: "query-run", title: t`Run the query`, group: "Query", shortcut: "mod+enter", run, disabled: blocked },
  ]);

  const columns = useMemo(() => data?.grid.columns ?? [], [data]);
  // A chart of an earlier query may name columns that this one does not have.
  const known = (name: string | undefined) => !name || columns.some((column) => column.name === name);
  const fits = chart && known(chart.x) && known(chart.row) ? chart : specResult(columns);
  const names = useMemo(() => completions(sources.data ?? []), [sources.data]);
  return (
    <Page className="max-w-none">
      <PageHeader
        title={t`Query`}
        description={
          <Trans>
            Polars SQL over every dataset in <Name>{env}</Name>. It reads whole datasets and changes nothing.
          </Trans>
        }
        actions={
          <>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" disabled={!recent.length}>
                  <HistoryIcon /> <Trans>Recent</Trans>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="max-h-96 w-96">
                {recent.map((item) => (
                  <DropdownMenuItem key={item} onSelect={() => setText(item)}>
                    <span className="line-clamp-2 font-mono text-xs">{item}</span>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
            <Button variant="outline" disabled={!text.trim()} onClick={() => void share()}>
              <LinkIcon /> <Trans>Copy link</Trans>
            </Button>
            <FlowAdd query={text} sources={sources.data ?? []} />
            <ActionButton blocked={blocked} disabled={!text.trim()} onClick={run}>
              {isFetching ? <Spinner /> : <PlayIcon />} <Trans context="verb">Run</Trans>
              <Kbd className="bg-transparent text-inherit">{shortcutKeys("mod+enter").join("")}</Kbd>
            </ActionButton>
          </>
        }
      />
      <div data-guide="query" className="grid items-start gap-6 lg:grid-cols-[250px_minmax(0,1fr)]">
        <TableList
          sources={sources}
          onInsert={(name) => setText(text.trim() ? `${text.trimEnd()} ${name}` : startOf(name))}
        />
        <div className="min-w-0 space-y-6">
          <Card className="h-56 overflow-hidden py-0">
            <Suspense fallback={<Skeleton className="m-4 h-32" />}>
              <CodeEditor path="query.sql" value={text} onChange={setText} onRun={run} names={names} wrap />
            </Suspense>
          </Card>
          <Card className="gap-0 overflow-hidden py-0">
            <div className="flex min-h-12 items-center gap-3 border-b px-4 py-2 text-xs text-muted-foreground">
              <span className="truncate" aria-live="polite">
                {data ? summary(data.grid.rows.length, data.about.total) : t`Result`}
              </span>
              {data && asked && (
                <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
                  <ResultMenu query={asked.query} rows={data.about.total} />
                  {view === "table" && (
                    <AddToReport item={{ type: "table", query: asked.query }} title={t`Table`} disabled={isFetching} />
                  )}
                  <ToggleGroup
                    type="single"
                    size="sm"
                    variant="outline"
                    value={view}
                    onValueChange={(value) => value && setView(value)}
                  >
                    <ToggleGroupItem value="table">
                      <Table2Icon /> <Trans>Table</Trans>
                    </ToggleGroupItem>
                    <ToggleGroupItem value="chart">
                      <ChartColumnIcon /> <Trans>Chart</Trans>
                    </ToggleGroupItem>
                  </ToggleGroup>
                </div>
              )}
            </div>
            <Problem error={error} blocked={blocked} />
            {!data || !asked ? (
              !error &&
              !blocked && (
                <p className="p-10 text-center text-sm text-muted-foreground">
                  {isFetching
                    ? t`Running the query…`
                    : linked
                      ? t`This query came with a link. Read it, and then click Run to see its rows.`
                      : t`Run a query to see its rows, or click a dataset to start one.`}
                </p>
              )
            ) : view === "table" || !fits ? (
              <DataTable grid={data.grid} className={cn("h-112", isFetching && "opacity-60")} />
            ) : (
              <ChartBuilder
                source={{ query: asked.query }}
                version={String(asked.at)}
                columns={columns}
                spec={fits}
                onSpec={setChart}
                actions={
                  <AddToReport
                    item={{ type: "chart", query: asked.query, ...fits }}
                    title={specTitle(fits)}
                    disabled={specMissing(fits) !== null}
                  />
                }
              />
            )}
          </Card>
        </div>
      </div>
    </Page>
  );
}

/** The first rows of a longer result are never mistaken for all of it. */
const summary = (shown: number, total: number) =>
  shown < total
    ? t`First ${count(shown)} of ${count(total)} rows. A chart counts all of them`
    : t`${count(total)} rows`;

const completions = (sources: Source[]) => [
  ...sources.map((source) => ({ name: source.name, detail: t`dataset` })),
  ...[
    ...Map.groupBy(
      sources.flatMap((source) => source.columns.map((column) => ({ column: column.name, dataset: source.name }))),
      (item) => item.column,
    ),
  ].map(([name, found]) => ({ name, detail: found.map((item) => item.dataset).join(", ") })),
];
