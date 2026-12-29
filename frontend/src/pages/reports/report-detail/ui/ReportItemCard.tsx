import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";
import { cn } from "cn";
import { LockIcon, SquareArrowOutUpRightIcon } from "lucide-react";
import { type ReactNode, useRef } from "react";

import { filtersRead } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { ProjectMarkdown } from "@/entities/flow";
import { type ReportItem, type Width, widthOf } from "@/entities/report";
import { type Cell, nestedText } from "@/shared/lib/arrow";
import { ago, count, figure, moment } from "@/shared/lib/format";
import { Button } from "@/shared/ui/button";
import { Card } from "@/shared/ui/card";
import { Skeleton } from "@/shared/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";
import { chartNote, ChartPlot, PictureMenu, specRead, specTitle } from "@/widgets/chart-builder";

import type { Answer } from "../model/use-report";

/** How many of twelve columns an item takes, by the room that the report has. Paper has the room of the second step. */
const SPANS: Record<Width, string> = {
  quarter: "col-span-12 @2xl:col-span-6 @4xl:col-span-3",
  third: "col-span-12 @2xl:col-span-4",
  half: "col-span-12 @2xl:col-span-6",
  two_thirds: "col-span-12 @2xl:col-span-8",
  full: "col-span-12",
};
/** Two key figures fit beside each other on a phone. */
const FIGURES: Partial<Record<Width, string>> = {
  quarter: "col-span-6 @2xl:col-span-3",
  third: "col-span-6 @2xl:col-span-4",
  half: "col-span-6",
};

export function spanOf(item: ReportItem): string {
  const width = widthOf(item);
  return (item.kind === "figure" ? FIGURES[width] : undefined) ?? SPANS[width];
}

type Props = {
  item: ReportItem;
  answer: Answer | undefined;
  /** Whether the numbers are not for this person. The page says why. */
  hidden: boolean;
  pending: boolean;
  /** Whether it says how old its data is, because the items of the report differ. */
  aged: boolean;
};

/** One part of a report, as it is read. */
export function ReportItemCard(props: Props) {
  const { item } = props;
  if (item.type === "text")
    return (
      <section className={cn("py-1", spanOf(item))}>
        {item.title && <h2 className="mb-1 text-lg font-extrabold">{item.title}</h2>}
        <ProjectMarkdown text={String(item.text ?? "")} page className="max-w-3xl" />
      </section>
    );
  return <DataItem {...props} />;
}

function DataItem({ item, answer, hidden, pending, aged }: Props) {
  const plot = useRef<HTMLDivElement>(null);
  const spec = item.type === "chart" ? specRead(item) : undefined;
  const chart = answer?.chart;
  const title = item.title || (spec ? specTitle(spec, chart?.every) : t`Table`);
  const single = spec?.kind === "figure";
  const age = aged && answer?.built_at ? t`built ${ago(answer.built_at)}` : "";
  // A number of rows says itself how many there are.
  const counted = single && (spec.measure ?? "count") === "count";
  const shown = chart && !counted ? chartNote(chart) : answer?.table ? tableNote(answer.table) : "";
  let content: ReactNode;
  if (hidden) content = <LockIcon className="size-4 text-muted-foreground" aria-label={t`Not shown`} />;
  else if (answer?.error) content = <p className="py-4 text-sm text-destructive-ink">{answer.error}</p>;
  else if (answer?.table) content = <Rows table={answer.table} />;
  else if (chart && spec)
    content =
      chart.points.length || single ? (
        <ChartPlot spec={spec} answer={chart} height="h-64" />
      ) : (
        <p className="py-10 text-center text-sm text-muted-foreground">
          <Trans>No rows to draw</Trans>
        </p>
      );
  else if (pending) content = <Skeleton className={single ? "h-10 w-28" : "h-64"} aria-busy="true" />;
  else
    content = (
      <p className="py-4 text-sm text-muted-foreground">
        <Trans>Its numbers show once the report is saved</Trans>
      </p>
    );
  return (
    <Card className={cn("group/card min-w-0 gap-3 p-5 print:break-inside-avoid print:shadow-none", spanOf(item))}>
      <div className="flex items-start gap-2">
        <h2 className={cn("min-w-0 flex-1 text-sm font-bold", single && "text-muted-foreground")}>{title}</h2>
        <div className="-my-1.5 -mr-2 flex shrink-0 opacity-0 group-focus-within/card:opacity-100 group-hover/card:opacity-100 pointer-coarse:opacity-100 print:hidden">
          <Source item={item} />
          {chart && !single && <PictureMenu holder={plot} title={title} answer={chart} small />}
        </div>
      </div>
      <div ref={plot} className="min-w-0 flex-1">
        {content}
      </div>
      {(shown || age) && !answer?.error && !hidden && (
        <p className="text-xs text-muted-foreground" title={answer?.built_at ? moment(answer.built_at) : undefined}>
          {[shown, age].filter(Boolean).join(" · ")}
        </p>
      )}
    </Card>
  );
}

/** Leads to where the numbers can be explored. */
function Source({ item }: { item: ReportItem }) {
  const { project, env, allowed } = useEnvironment();
  if (allowed("dataset:preview")) return null;
  const spec = item.type === "chart" ? specRead(item) : undefined;
  const filters = filtersRead(item.filters);
  return (
    <Button variant="ghost" size="icon-sm" asChild>
      {item.query ? (
        <Link
          to="/projects/$project/query"
          params={{ project }}
          search={{ env, query: item.query, ...(spec ? { chart: spec } : {}) }}
          aria-label={t`Open the query`}
          title={t`Open the query`}
        >
          <SquareArrowOutUpRightIcon />
        </Link>
      ) : (
        <Link
          to="/projects/$project/datasets/$node"
          params={{ project, node: item.dataset ?? "" }}
          search={{
            env,
            tab: spec ? ("charts" as const) : ("data" as const),
            ...(filters.length ? { filters } : {}),
            ...(spec ? { chart: spec } : {}),
          }}
          aria-label={t`Open the dataset`}
          title={t`Open the dataset`}
        >
          <SquareArrowOutUpRightIcon />
        </Link>
      )}
    </Button>
  );
}

type TableAnswer = NonNullable<Answer["table"]>;
const tableNote = ({ rows, total }: TableAnswer) =>
  rows.length < total ? t`${count(rows.length)} of ${count(total)} rows` : t`${count(total)} rows`;

function cellText(value: Cell | object): string {
  if (value === null) return "–";
  if (typeof value === "number") return figure(value);
  return typeof value === "object" ? nestedText(value) : String(value).replace(/^(\d{4}-\d\d-\d\d)T/, "$1 ");
}

function Rows({ table }: { table: TableAnswer }) {
  const numeric = table.columns.map((column) => /^(U?Int|Float|Decimal)/.test(column.type));
  if (!table.rows.length)
    return (
      <p className="py-10 text-center text-sm text-muted-foreground">
        <Trans>No rows</Trans>
      </p>
    );
  return (
    <Table className="print:text-xs">
      <TableHeader>
        <TableRow>
          {table.columns.map((column, index) => (
            <TableHead
              key={column.name}
              className={cn("h-9 first:pl-2 last:pr-2 print:px-1", numeric[index] && "text-right")}
            >
              {column.name}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {table.rows.map((row, index) => (
          <TableRow key={index}>
            {row.map((value, column) => (
              <TableCell
                key={table.columns[column]?.name}
                className={cn(
                  "py-1.5 first:pl-2 last:pr-2 print:px-1 print:whitespace-normal",
                  numeric[column] && "text-right tabular-nums",
                )}
              >
                {cellText(value as Cell)}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
