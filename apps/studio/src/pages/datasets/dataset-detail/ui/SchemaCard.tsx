import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { PinIcon } from "lucide-react";
import type { ReactNode } from "react";

import { typeShort } from "@/entities/dataset";
import type { Column } from "@/shared/api";
import { MarkdownLine } from "@/shared/kit";
import { count, figure, share } from "@/shared/lib/format";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { Histogram } from "@/widgets/data-table";

/** Above it, the engine estimates distinct values and quantiles. */
const EXACT = 1_000_000;

/** The end of a range: a number, or a text or time as it is. */
export const valueText = (value: unknown) =>
  typeof value === "number" ? figure(value) : typeof value === "string" ? value.slice(0, 19) : "–";

type Props = {
  columns: Column[];
  described: Record<string, string>;
  total: number;
  pinned: boolean;
  /** Opens the profile of a column. */
  onOpen: (name: string) => void;
  note?: ReactNode;
};

/** Every column with what the build has counted. */
export function SchemaCard({ columns, described, total, pinned, onOpen, note }: Props) {
  return (
    <Card className="gap-4 self-start overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Schema</Trans>
        </CardTitle>
        <CardDescription>
          {plural(columns.length, { one: "# column.", other: "# columns." })}{" "}
          {total > EXACT
            ? t`The statistics come from all ${count(total)} rows, with estimates for distinct values and quantiles.`
            : t`The statistics come from all ${count(total)} rows and are exact.`}{" "}
          <Trans>Click a column to see its profile.</Trans>
          {pinned && (
            <span className="ml-2 inline-flex items-center gap-1">
              <PinIcon className="size-3" /> <Trans>pinned by a contract</Trans>
            </span>
          )}
        </CardDescription>
        {note}
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>
              <Trans>Column</Trans>
            </TableHead>
            <TableHead>
              <Trans>Type</Trans>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Nulls</Trans>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Distinct</Trans>
            </TableHead>
            <TableHead className="text-right">
              <Trans>Median</Trans>
            </TableHead>
            <TableHead>
              <Trans>Range</Trans>
            </TableHead>
            <TableHead>
              <Trans>Distribution</Trans>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {columns.map((column) => (
            <TableRow key={column.name} className="cursor-pointer" onClick={() => onOpen(column.name)}>
              <TableCell>
                {/* The row is only a larger target for the mouse. The keyboard and screen readers have this button. */}
                <button
                  type="button"
                  className="font-mono text-[0.8125rem] hover:underline"
                  aria-haspopup="dialog"
                  onClick={(event) => {
                    event.stopPropagation();
                    onOpen(column.name);
                  }}
                >
                  {column.name}
                </button>
                {described[column.name] && (
                  <div className="max-w-56 truncate text-xs text-muted-foreground">
                    <MarkdownLine text={described[column.name] ?? ""} />
                  </div>
                )}
              </TableCell>
              <TableCell>
                <Badge variant="outline" className="font-normal" title={column.type}>
                  {typeShort(column.type)}
                </Badge>
              </TableCell>
              <TableCell className="text-right tabular-nums">{share(column.nulls, total)}</TableCell>
              <TableCell className="text-right tabular-nums">
                {column.distinct === null ? "–" : count(column.distinct)}
              </TableCell>
              <TableCell className="text-right tabular-nums">
                {column.median === null ? "" : figure(column.median)}
              </TableCell>
              <TableCell className="max-w-44 truncate text-xs text-muted-foreground tabular-nums">
                {column.min !== null && column.min !== undefined
                  ? `${valueText(column.min)} … ${valueText(column.max)}`
                  : ""}
              </TableCell>
              <TableCell>
                <Histogram column={column} total={total} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
