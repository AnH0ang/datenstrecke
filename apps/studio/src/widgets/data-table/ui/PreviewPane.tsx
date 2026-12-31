import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ChartColumnIcon, SearchIcon } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { useSettledOverrides } from "@/entities/flow";
import { previewCreate, profileRun, type ProfileRunOutput } from "@/shared/api";
import { Problem } from "@/shared/kit";
import { type Grid, rowsRead } from "@/shared/lib/arrow";
import { count } from "@/shared/lib/format";
import { useStored } from "@/shared/lib/storage";
import { Input } from "@datenstrecke/ui/components/input";
import { Toggle } from "@datenstrecke/ui/components/toggle";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { gridView, PLAIN, type View } from "../model/view";
import { ColumnsMenu } from "./ColumnsMenu";
import { type ColumnHead, DataTable, type PickedCell } from "./DataTable";

/** Which rows of the inputs are read. `by` is the column of a key, or the condition of a filter. */
export type Sample = { kind: "first" | "last" | "random" | "key" | "filter"; by: string };

export type PreviewRequest = {
  /** A dataset, for its rows, or a transform, for what it would write. */
  node: string;
  /** Of a transform: the output port whose rows are asked for. */
  output?: string;
  ops?: number | null;
  violations?: number | null;
  rows?: number;
  /** How many rows to read of each input. */
  limit?: number;
  sample?: Sample;
};
/** One run of the unsaved text as it was at a moment. A later moment asks again, also for the same text. */
export type Trial = { at: number; overrides: Record<string, string> };
type About = { rows: number; limit: number; sampled: boolean; total: number | null; outputs: string[]; output: string };

/**
 * Rows of a dataset, or of what a transform would write, for the text as it is being edited.
 * With a trial it is the text of that trial, so that typing alone runs nothing.
 */
export function usePreview(request: PreviewRequest | null, trial?: Trial) {
  const { path, query, allowed } = useEnvironment();
  const settled = useSettledOverrides();
  const overrides = trial?.overrides ?? settled;
  const blocked = allowed("dataset:preview");
  const found = useQuery({
    queryKey: ["preview", path.project, query.env, request, overrides, trial?.at],
    queryFn: async ({ signal }) => {
      const body = { ...request, node: request?.node ?? "", overrides };
      return rowsRead<About>(await previewCreate({ path, query, body, signal, parseAs: "blob", throwOnError: true }));
    },
    enabled: request !== null && !blocked,
    placeholderData: (previous, before) => {
      const asked = before?.queryKey[3] as PreviewRequest | null | undefined;
      return asked?.node === request?.node ? keepPreviousData(previous) : undefined;
    },
    staleTime: 60_000,
    retry: false,
  });
  return { ...found, blocked };
}

/** What the columns of the same rows hold. It is asked for once the rows are there, because they matter more. */
function useProfile(request: PreviewRequest, enabled: boolean) {
  const { path, query } = useEnvironment();
  const overrides = useSettledOverrides();
  const { node, output, ops, limit, sample } = request;
  const asked = { node, output, ops, limit, sample };
  return useQuery<ProfileRunOutput>({
    queryKey: ["profile", path.project, query.env, asked, overrides],
    queryFn: async ({ signal }) =>
      (await profileRun({ path, query, body: { ...asked, overrides }, signal, throwOnError: true })).data,
    enabled,
    placeholderData: (previous, before) =>
      (before?.queryKey[3] as PreviewRequest | undefined)?.node === request.node
        ? keepPreviousData(previous)
        : undefined,
    staleTime: 60_000,
    retry: false,
  });
}

/** What the rows are: a sample is never mistaken for the data. */
function described(about: About, grid: Grid, sample: Sample | undefined, broken: string | undefined): string {
  if (broken) {
    const found = grid.rows.length;
    return found < about.limit
      ? plural(found, { one: `# row that breaks ${broken}`, other: `# rows that break ${broken}` })
      : t`The first ${count(found)} rows that break ${broken}`;
  }
  const size = [
    plural(grid.rows.length, { one: "# row", other: "# rows" }),
    plural(grid.columns.length, { one: "# column", other: "# columns" }),
  ].join(", ");
  if (about.total !== null) return t`First ${size} · the built snapshot has ${count(about.total)} rows`;
  if (!about.sampled) return t`First ${size}`;
  const most = count(about.limit);
  const source = {
    first: t`at most ${most} rows of each input`,
    last: t`the last ${most} rows of each input`,
    random: t`${most} random rows of each input`,
    key: t`whole values of ${sample?.by ?? ""}, about ${most} rows of each input`,
    filter: t`at most ${most} rows where ${sample?.by ?? ""}`,
  }[sample?.kind ?? "first"];
  return sample?.kind === "last" ? t`Sample · last ${size}, from ${source}` : t`Sample · first ${size}, from ${source}`;
}

type Props = {
  request: PreviewRequest;
  trial?: Trial;
  marked?: Set<string>;
  /** Offers a summary above each column. It is worked out by the server, from every row that the preview reads. */
  profiled?: boolean;
  header?: (column: ColumnHead, content: ReactNode) => ReactNode;
  onCell?: ((cell: PickedCell) => void) | undefined;
  /** The check that the rows break, when these are asked for. */
  broken?: string;
  actions?: ReactNode;
  className?: string;
};

export function PreviewPane({
  request,
  trial,
  marked,
  profiled = false,
  header,
  onCell,
  broken,
  actions,
  className,
}: Props) {
  const [output, setOutput] = useState<string | undefined>();
  const asked = useMemo(() => (output ? { ...request, output } : request), [request, output]);
  const { data, error, isFetching, blocked } = usePreview(asked, trial);
  const [summaries, setSummaries] = useStored("preview:summaries", true);
  const profile = useProfile(asked, profiled && summaries && Boolean(data) && !isFetching && !error);
  // A view belongs to the columns of one node.
  const [views, setViews] = useState<{ node: string; view: View }>({ node: request.node, view: PLAIN });
  const view = views.node === request.node ? views.view : PLAIN;
  const setView = (next: View) => setViews({ node: request.node, view: next });
  const shown = useMemo(() => data && gridView(data.grid, view), [data, view]);
  const about = error
    ? t`Last valid preview`
    : data
      ? described(data.about, data.grid, request.sample, broken)
      : t`Preview`;
  return (
    <div className={cn("flex min-h-0 flex-col bg-card", className)}>
      <div className="flex min-h-10 shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b px-4 py-1.5 text-xs text-muted-foreground">
        {data && data.about.outputs.length > 1 && (
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            value={data.about.output}
            onValueChange={(value) => value && setOutput(value)}
          >
            {data.about.outputs.map((name) => (
              <ToggleGroupItem key={name} value={name} className="font-mono text-xs">
                {name}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        )}
        <span className="min-w-0 flex-1 basis-40 truncate" title={about} role="status">
          {view.text && shown && data
            ? t`${count(shown.rows.length)} of these ${count(data.grid.rows.length)} rows hold “${view.text}”`
            : about}
        </span>
        {isFetching && <Spinner className="size-3.5" />}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-x-2 gap-y-1">
          {data && shown && (
            <>
              <div className="relative">
                <SearchIcon className="pointer-events-none absolute top-1.5 left-1.5 size-3" />
                <Input
                  value={view.text}
                  onChange={(event) => setView({ ...view, text: event.target.value })}
                  onKeyDown={(event) => event.key === "Escape" && setView({ ...view, text: "" })}
                  placeholder={t`Find in these rows`}
                  aria-label={t`Find in these rows`}
                  className="h-6 w-36 pr-1 pl-6 text-xs md:text-xs"
                />
              </div>
              <ColumnsMenu columns={data.grid.columns} view={view} onChange={setView} />
            </>
          )}
          {profiled && (
            <Toggle
              pressed={summaries}
              onPressedChange={setSummaries}
              className="h-6 min-w-0 gap-1 px-1.5 text-xs [&_svg]:size-3!"
              title={t`Show what each column holds`}
            >
              <ChartColumnIcon /> <Trans>Summary</Trans>
            </Toggle>
          )}
          {actions}
        </div>
      </div>
      <Problem error={error} blocked={blocked} />
      {shown ? (
        <DataTable
          grid={shown}
          className={cn("min-h-0 flex-1", isFetching && "opacity-60")}
          profile={profiled && summaries ? profile.data : undefined}
          outdated={profile.isPlaceholderData}
          onCell={onCell}
          {...(marked ? { marked } : {})}
          {...(header ? { header } : {})}
        />
      ) : (
        !error &&
        !blocked && (
          <p className="p-6 text-center text-sm text-muted-foreground">
            <Trans>Reading the first rows…</Trans>
          </p>
        )
      )}
    </div>
  );
}
