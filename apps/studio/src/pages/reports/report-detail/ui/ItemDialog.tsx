import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { DatabaseIcon, PlayIcon, TerminalIcon } from "lucide-react";
import { Suspense, useMemo, useState } from "react";

import { filtersRead } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import type { ReportItem } from "@/entities/report";
import { nodeListOptions } from "@/shared/api";
import { Combobox, Problem } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { ChartBuilder, type ChartSpec, specMissing, specRead, specResult, specStart } from "@/widgets/chart-builder";
import { CodeEditor } from "@/widgets/code-editor";
import { FilterBar } from "@/widgets/data-table";

import type { Column } from "../model/listing";
import { useColumns } from "../model/use-columns";
import { useDraftNumbers } from "../model/use-draft-numbers";
import { Shown, titleOf } from "./ReportItemCard";
import { TableSettings } from "./TableSettings";

type Props = {
  item: ReportItem;
  isNew: boolean;
  onDone: (item: ReportItem) => void;
  onClose: () => void;
};

/** The settings of a chart that a table with other columns can still have, or else a first chart of it. */
function specOf(item: ReportItem, columns: Column[]): ChartSpec | null {
  const spec = specRead(item);
  const known = (name: string | undefined) => !name || columns.some((column) => column.name === name);
  if (spec && [spec.x, spec.y, spec.row, spec.color, spec.trend].every(known)) return spec;
  if (spec?.kind === "figure") return { kind: "figure", x: "" };
  return item.query ? specResult(columns) : specStart(columns);
}

/** What a chart or a table shows, with a preview. The page of the report stays as it is until this is done. */
export function ItemDialog({ item: start, isNew, onDone, onClose }: Props) {
  const { path, query, allowed } = useEnvironment();
  const blocked = allowed("dataset:preview");
  const [item, setItem] = useState(start);
  const [source, setSource] = useState(start.query ? "query" : "dataset");
  const [text, setText] = useState(start.query ?? "");
  const { data } = useQuery(nodeListOptions({ path, query }));
  const tables = (data?.nodes ?? []).filter((node) => node.role === "dataset" && node.kind === "table");
  const sourced = Boolean(item.dataset || item.query);
  const { columns, pending, error, problem } = useColumns([item]);
  // The bar forgets what is half typed when it gets other filters.
  const conditions = useMemo(() => filtersRead(item.filters), [item.filters]);
  const spec = item.type === "chart" && columns.length ? specOf(item, columns) : null;
  const heading =
    item.type === "table"
      ? { add: t`Add a table`, edit: t`Edit the table` }
      : item.kind === "figure"
        ? { add: t`Add a key figure`, edit: t`Edit the key figure` }
        : { add: t`Add a chart`, edit: t`Edit the chart` };

  const read = (from: Partial<ReportItem>) => {
    setItem({ ...item, dataset: undefined, query: undefined, ...from } as ReportItem);
  };
  const run = () => text.trim() && read({ query: text });
  const typed = source === "query" && text.trim() !== "" && text !== item.query;
  const { type, title, hide_title, note, width, place, dataset, filters } = item;
  /** What does not depend on the kind of chart. */
  const base = { type, title, hide_title, note, width, place, dataset, query: item.query, filters };
  const ready = sourced && !typed && (item.type === "table" || (spec !== null && specMissing(spec) === null));

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        className="flex h-[min(92svh,900px)] flex-col gap-0 overflow-hidden p-0 sm:max-w-[min(94vw,1200px)]"
        // A click beside it would throw the settings away.
        onInteractOutside={(event) => event.preventDefault()}
      >
        <DialogHeader className="border-b px-4 py-3">
          <DialogTitle>{isNew ? heading.add : heading.edit}</DialogTitle>
          <DialogDescription className="sr-only">
            <Trans>Choose what it reads and what it shows</Trans>
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2">
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            aria-label={t`What it reads`}
            value={source}
            onValueChange={(value) => value && setSource(value)}
          >
            <ToggleGroupItem value="dataset">
              <DatabaseIcon /> <Trans>Dataset</Trans>
            </ToggleGroupItem>
            <ToggleGroupItem value="query">
              <TerminalIcon /> <Trans>Query</Trans>
            </ToggleGroupItem>
          </ToggleGroup>
          {source === "dataset" ? (
            <Combobox
              label={t`Dataset`}
              className="h-8 w-72 max-w-full"
              placeholder={t`Choose a dataset`}
              value={item.dataset ?? ""}
              options={tables.map((node) => ({ value: node.node }))}
              onChange={(dataset) => read({ dataset })}
            />
          ) : (
            <Button size="sm" variant={typed ? "default" : "outline"} disabled={!text.trim()} onClick={run}>
              <PlayIcon /> <Trans>Run</Trans>
            </Button>
          )}
          {sourced && pending && !blocked && <Spinner className="size-3.5" />}
        </div>
        {source === "query" && (
          <div className="h-36 shrink-0 border-b">
            <Suspense fallback={<Skeleton className="m-4 h-24" />}>
              <CodeEditor
                path="report-item.sql"
                value={text}
                onChange={setText}
                onRun={run}
                names={tables.map((node) => ({ name: node.node, detail: "dataset" }))}
                wrap
              />
            </Suspense>
          </div>
        )}
        {columns.length > 0 && (
          <FilterBar columns={columns} filters={conditions} onChange={(next) => setItem({ ...item, filters: next })} />
        )}
        <div className="min-h-0 flex-1 overflow-auto bg-card">
          <Problem error={error} blocked={blocked} />
          {blocked ? null : problem ? (
            <p role="alert" className="p-4 text-sm text-destructive-ink">
              {problem}
            </p>
          ) : !columns.length ? (
            <p className="p-10 text-center text-sm text-muted-foreground">
              {sourced && pending
                ? t`Reading the columns…`
                : source === "query"
                  ? t`Write a query over your datasets, and run it to see its result.`
                  : t`Choose the dataset to show.`}
            </p>
          ) : item.type === "table" ? (
            <TablePart item={item} columns={columns} onChange={(change) => setItem({ ...item, ...change })} />
          ) : (
            spec && (
              <ChartBuilder
                source={item.query ? { query: item.query } : { node: item.dataset ?? "" }}
                version="report"
                columns={columns}
                filters={conditions}
                spec={spec}
                onSpec={(next) => setItem({ ...base, ...next } as ReportItem)}
              />
            )
          )}
        </div>
        <DialogFooter className="border-t px-4 py-3">
          <Button variant="outline" onClick={onClose}>
            <Trans>Cancel</Trans>
          </Button>
          <Button disabled={!ready} onClick={() => onDone(spec ? ({ ...base, ...spec } as ReportItem) : item)}>
            {isNew ? t`Add to the report` : t`Apply`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function TablePart({
  item,
  columns,
  onChange,
}: {
  item: ReportItem;
  columns: Column[];
  onChange: (change: Partial<ReportItem>) => void;
}) {
  const { answerOf, error, pending } = useDraftNumbers([item]);
  const [last, setLast] = useState<ReturnType<typeof answerOf>>();
  const answer = answerOf(item);
  // The rows stay while the ones with the new settings are on their way.
  if (answer && answer !== last) setLast(answer);
  const shown = answer ?? last;
  return (
    <div className="grid lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className={cn("min-w-0 p-4", pending && "opacity-60")}>
        <Problem error={error} blocked={undefined} />
        {shown?.error ? (
          <p role="alert" className="text-sm text-destructive-ink">
            {shown.error}
          </p>
        ) : shown ? (
          <Shown item={item} answer={shown} title={titleOf(item)} />
        ) : (
          <Skeleton className="h-64" aria-busy="true" />
        )}
      </div>
      <div className="order-first border-b p-4 lg:order-0 lg:border-b-0 lg:border-l">
        <TableSettings item={item} columns={columns} onChange={onChange} />
      </div>
    </div>
  );
}
