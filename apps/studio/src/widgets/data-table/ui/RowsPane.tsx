import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import type { Filter } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { rowList } from "@/shared/api";
import { IconButton, Problem } from "@/shared/kit";
import { rowsRead } from "@/shared/lib/arrow";
import { count } from "@/shared/lib/format";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { DataTable, type Sort } from "./DataTable";
import { FilterBar } from "./FilterBar";

const PAGE = 1_000;

type Props = {
  node: string;
  /** What the rows belong to, such as the fingerprint of the snapshot. Another one reads them again. */
  version: string;
  /** The fingerprint of an older snapshot, whose rows are shown in the place of the current ones. */
  snapshot?: string;
  columns: { name: string; type: string }[];
  filters: Filter[];
  onFilters: (filters: Filter[]) => void;
  actions?: ReactNode;
  className?: string;
};

/** Every row of a dataset, page by page. Filters and the order count for all of them. */
export function RowsPane({ node, version, snapshot = "", columns, filters, onFilters, actions, className }: Props) {
  const { path, query, allowed } = useEnvironment();
  const [sort, setSort] = useState<Sort | null>(null);
  const [page, setPage] = useState({ of: "", offset: 0 });
  // Other rows, or the same ones in another order, start on their first page.
  const of = JSON.stringify([node, version, filters, sort]);
  const offset = page.of === of ? page.offset : 0;
  const turn = (to: number) => setPage({ of, offset: Math.max(to, 0) });
  const blocked = allowed("dataset:preview");
  const { data, error, isFetching } = useQuery({
    queryKey: ["rows", path.project, query.env, node, version, filters, sort, offset],
    queryFn: async ({ signal }) => {
      const body = {
        filters,
        sort: sort?.column ?? "",
        descending: sort?.down ?? false,
        offset,
        rows: PAGE,
        snapshot,
      };
      const answer = await rowList({
        path: { ...path, node },
        query,
        body,
        signal,
        parseAs: "blob",
        throwOnError: true,
      });
      // The rows know their filters, because they stay on screen while the next ones are read.
      return { ...(await rowsRead<{ offset: number; total: number }>(answer)), filters };
    },
    enabled: !blocked,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    retry: false,
  });
  const about = data?.about;
  const last = about ? about.offset + (data?.grid.rows.length ?? 0) : 0;
  const from = count(about ? about.offset + 1 : 0);
  const to = count(last);
  const total = count(about?.total ?? 0);
  const filtered = data?.filters.length ?? 0;
  const known = columns.length ? columns : (data?.grid.columns ?? []);
  return (
    <div className={cn("flex min-h-0 flex-col bg-card", className)}>
      <div className="flex min-h-10 shrink-0 items-center gap-3 border-b px-4 py-1.5 text-xs text-muted-foreground">
        <span className="truncate" aria-live="polite">
          {!about
            ? t`Rows`
            : about.total === 0
              ? filtered > 0
                ? plural(filtered, { one: "No rows that fit the filter", other: "No rows that fit the filters" })
                : t`No rows`
              : filtered > 0
                ? plural(filtered, {
                    one: `Rows ${from} to ${to} of ${total} that fit the filter`,
                    other: `Rows ${from} to ${to} of ${total} that fit the filters`,
                  })
                : t`Rows ${from} to ${to} of ${total}`}
        </span>
        {isFetching && <Spinner className="size-3.5" />}
        <div className="ml-auto flex items-center gap-1">
          {actions}
          <IconButton
            label={t`Previous rows`}
            size="icon-xs"
            disabled={offset === 0 || isFetching}
            onClick={() => turn(offset - PAGE)}
          >
            <ChevronLeftIcon />
          </IconButton>
          <IconButton
            label={t`Next rows`}
            size="icon-xs"
            disabled={!about || last >= about.total || isFetching}
            onClick={() => turn(offset + PAGE)}
          >
            <ChevronRightIcon />
          </IconButton>
        </div>
      </div>
      {!blocked && <FilterBar filters={filters} onChange={onFilters} columns={known} />}
      <Problem error={error} blocked={blocked} />
      {data ? (
        <DataTable
          grid={data.grid}
          sorting={{ sort, onSort: setSort }}
          offset={data.about.offset}
          className={cn("min-h-0 flex-1", isFetching && "opacity-60")}
        />
      ) : (
        !error &&
        !blocked && (
          <p className="p-6 text-center text-sm text-muted-foreground">
            <Trans>Reading the rows…</Trans>
          </p>
        )
      )}
    </div>
  );
}
