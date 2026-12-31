import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ArrowRightIcon, ChevronLeftIcon, ChevronRightIcon, XIcon } from "lucide-react";
import { useState } from "react";

import type { Compared, Kind, Rules } from "@/entities/comparison";
import { useAllowed } from "@/entities/session";
import { differenceList } from "@/shared/api";
import { language, word } from "@/shared/i18n";
import { IconButton, Problem } from "@/shared/kit";
import { type Cell, rowsRead } from "@/shared/lib/arrow";
import { count } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { differencesRead, type Pair } from "../model/differences";

const PAGE = 100;
const number = new Intl.NumberFormat(language, { maximumFractionDigits: 6 });
const shown = (value: Cell) =>
  value === null ? "null" : typeof value === "number" ? number.format(value) : String(value);

const NONE: Record<Kind, string> = {
  changed: t`No row changed`,
  added: t`No row was added`,
  removed: t`No row was removed`,
};

type Props = {
  compared: Compared;
  rules: Rules;
  keys: string[];
  kind: Kind;
  /** Only the changed rows in which this column is different. */
  column: string;
  onColumn: (column: string) => void;
  /** How many rows there are, which the comparison has counted. */
  total: number;
};

/** The rows that are different, page by page. */
export function DifferenceRows({ compared, rules, keys, kind, column, onColumn, total }: Props) {
  const { project, env, node, before, after } = compared;
  const [here, there] = [useAllowed(project, env), useAllowed(project, before.environment)];
  const blocked = here("dataset:preview") ?? there("dataset:preview");
  const of = JSON.stringify([compared, rules, kind, column]);
  const [page, setPage] = useState({ of, offset: 0 });
  const offset = page.of === of ? page.offset : 0;
  const { data, error, isFetching } = useQuery({
    queryKey: ["differences", project, env, node, before, after.fingerprint, rules, kind, column, offset],
    queryFn: async ({ signal }) => {
      const answer = await differenceList({
        path: { project, node },
        query: { env },
        body: {
          before: before.fingerprint,
          after: after.fingerprint,
          against: before.environment,
          keys,
          tolerance: rules.tolerance,
          kind,
          column,
          offset,
          limit: PAGE,
        },
        signal,
        parseAs: "blob",
        throwOnError: true,
      });
      return { kind, ...differencesRead((await rowsRead(answer)).grid) };
    },
    enabled: !blocked && total > 0,
    placeholderData: keepPreviousData,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  const last = offset + (data?.rows.length ?? 0);
  return (
    <section>
      <div className="flex min-h-12 items-center gap-3 border-t px-5 py-2">
        <h3 className="text-sm font-bold">
          <Trans>Rows</Trans>
        </h3>
        <span className="text-xs text-muted-foreground" aria-live="polite">
          {!total
            ? NONE[kind]
            : data && `${t`${count(offset + 1)} to ${count(last)} of ${count(total)}`} · ${word(kind)}`}
        </span>
        {column && (
          <Button size="xs" variant="outline" onClick={() => onColumn("")}>
            <Trans>
              in <span className="font-mono">{column}</span>
            </Trans>{" "}
            <XIcon aria-label={t`Show all changed rows`} />
          </Button>
        )}
        {isFetching && <Spinner className="size-3.5" />}
        <div className="ml-auto flex items-center gap-1">
          <IconButton
            label={t`Previous rows`}
            size="icon-xs"
            disabled={offset === 0 || isFetching}
            onClick={() => setPage({ of, offset: Math.max(offset - PAGE, 0) })}
          >
            <ChevronLeftIcon />
          </IconButton>
          <IconButton
            label={t`Next rows`}
            size="icon-xs"
            disabled={last >= total || isFetching}
            onClick={() => setPage({ of, offset: offset + PAGE })}
          >
            <ChevronRightIcon />
          </IconButton>
        </div>
      </div>
      <Problem error={error} blocked={blocked} />
      {data && total > 0 && (
        <div
          className={cn("max-h-96 overflow-auto border-y", isFetching && "opacity-60")}
          tabIndex={0}
          role="region"
          aria-label={t`Rows that are different`}
        >
          <table className="w-full border-separate border-spacing-0 font-mono text-xs">
            <thead className="sticky top-0 z-10 bg-secondary text-secondary-foreground">
              <tr>
                {data.columns.map(({ name, type }) => (
                  <th
                    key={name}
                    className="max-w-72 border-r-1 border-b px-3 py-1.5 text-left whitespace-nowrap last:border-r-0"
                  >
                    <span className="block truncate font-bold">{name}</span>
                    <span className="block font-sans text-[0.6875rem] font-normal text-muted-foreground">
                      {type}
                      {keys.includes(name) && ` · ${t`key`}`}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row, index) => (
                <tr
                  key={index}
                  className={cn(
                    data.kind === "added" && "bg-success/20",
                    data.kind === "removed" && "bg-destructive/20",
                  )}
                >
                  {row.map((pair, at) => (
                    <Value key={data.columns[at]?.name} pair={pair} numeric={data.columns[at]?.numeric ?? false} />
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Value({ pair: { now, was }, numeric }: { pair: Pair; numeric: boolean }) {
  const text = was === undefined ? shown(now) : `${shown(was)} → ${shown(now)}`;
  return (
    <td
      title={text.length > 30 ? text : undefined}
      className={cn(
        "max-w-72 truncate border-r-1 border-b-1 border-border/20 px-3 py-1.5 whitespace-nowrap last:border-r-0",
        numeric && "text-right tabular-nums",
        was !== undefined && "bg-warning/25",
      )}
    >
      {was !== undefined && (
        <>
          <span className="text-muted-foreground">{shown(was)}</span>
          <ArrowRightIcon className="mx-1 inline size-3 text-muted-foreground" aria-label={t`now`} />
        </>
      )}
      <span className={cn(was !== undefined && "font-bold", now === null && "text-muted-foreground")}>
        {shown(now)}
      </span>
    </td>
  );
}
