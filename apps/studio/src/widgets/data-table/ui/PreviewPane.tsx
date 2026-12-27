import { Spinner } from "@datenstrecke/ui/components/spinner";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { type ReactNode, useMemo, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { useSettledOverrides } from "@/entities/flow";
import { errorCode, errorText, previewCreate } from "@/shared/api";
import { type Grid, gridRead } from "@/shared/lib/arrow";
import { count } from "@/shared/lib/format";

import { DataTable } from "./DataTable";

export type PreviewRequest = {
  /** A dataset, for its rows, or a transform, for what it would write. */
  node: string;
  /** Of a transform: the output port whose rows are asked for. */
  output?: string;
  ops?: number | null;
  violations?: number | null;
  rows?: number;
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
      const { data, response } = await previewCreate({
        path,
        query,
        body,
        signal,
        parseAs: "blob",
        throwOnError: true,
      });
      const about = JSON.parse(response.headers.get("X-Preview") ?? "{}") as About;
      return { grid: await gridRead(data as Blob), about };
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

/** What the rows are: a sample is never mistaken for the data. */
function described(about: About, grid: Grid): string {
  const shown = `${count(grid.rows.length)} rows, ${count(grid.columns.length)} columns`;
  if (about.total !== null) return `First ${shown} · the built snapshot has ${count(about.total)} rows`;
  return about.sampled
    ? `Sample · first ${shown}, from at most ${count(about.limit)} rows of each input`
    : `First ${shown}`;
}

type Props = {
  request: PreviewRequest;
  trial?: Trial;
  marked?: Set<string>;
  header?: (column: string, type: string, content: ReactNode) => ReactNode;
  actions?: ReactNode;
  className?: string;
};

export function PreviewPane({ request, trial, marked, header, actions, className }: Props) {
  const [output, setOutput] = useState<string | undefined>();
  const asked = useMemo(() => (output ? { ...request, output } : request), [request, output]);
  const { data, error, isFetching, blocked } = usePreview(asked, trial);
  const offline = errorCode(error) === "pool_offline" || errorCode(error) === "temporal_offline";
  return (
    <div className={cn("flex min-h-0 flex-col bg-card", className)}>
      <div className="flex min-h-10 shrink-0 items-center gap-3 border-b px-4 py-1.5 text-xs text-muted-foreground">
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
        <span className="truncate">
          {error ? "Last valid preview" : data ? described(data.about, data.grid) : "Preview"}
        </span>
        {isFetching && <Spinner className="size-3.5" />}
        <div className="ml-auto flex items-center gap-2">{actions}</div>
      </div>
      {(blocked || error) && (
        <p
          className={cn("shrink-0 border-b px-4 py-2 text-sm", offline ? "text-warning-ink" : "text-destructive-ink")}
          role="alert"
        >
          {blocked ?? (offline ? `${errorText(error)}. Editing and building still work.` : errorText(error))}
        </p>
      )}
      {data ? (
        <DataTable
          grid={data.grid}
          className={cn("min-h-0 flex-1", isFetching && "opacity-60")}
          {...(marked ? { marked } : {})}
          {...(header ? { header } : {})}
        />
      ) : (
        !error && !blocked && <p className="p-6 text-center text-sm text-muted-foreground">Reading the first rows…</p>
      )}
    </div>
  );
}
