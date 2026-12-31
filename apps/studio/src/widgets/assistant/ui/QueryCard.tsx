import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { PlayIcon, TriangleAlertIcon } from "lucide-react";
import { useState } from "react";

import { environmentOf, useEnvironment } from "@/entities/environment";
import { useAllowed } from "@/entities/session";
import { errorText } from "@/shared/api";
import { ActionButton, Ago, Name } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { type Queried, queryRead, type Result } from "../model/queries";
import { CellTable } from "./CellTable";

/** What a query gave, with where its rows come from and what speaks against them. */
const Rows = ({ result: { columns, rows, total, datasets } }: { result: Result }) => (
  <>
    <div className="space-y-2 border-t px-3 py-2.5">
      <p className="text-xs text-muted-foreground">
        {rows.length < total
          ? t`First ${count(rows.length)} of ${plural(total, { one: "# row", other: "# rows" })}`
          : plural(total, { one: "# row", other: "# rows" })}
      </p>
      {rows.length > 0 && <CellTable columns={columns} rows={rows} />}
    </div>
    <ul className="space-y-1.5 border-t px-3 py-2.5 text-xs" aria-label={t`Datasets of the query`}>
      {datasets.map(({ dataset, built_at, warnings }) => (
        <li key={dataset}>
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <span className="font-mono font-bold wrap-break-word">{dataset}</span>
            <span className="text-muted-foreground">
              {built_at ? (
                <>
                  <Trans>built</Trans> <Ago at={built_at} />
                </>
              ) : (
                t`keeps no snapshot, read by the query`
              )}
            </span>
          </div>
          {warnings.map((text) => (
            <p key={text} className="flex items-start gap-1.5 text-warning-ink">
              <TriangleAlertIcon className="mt-0.5 size-3 shrink-0" />
              <span className="min-w-0 wrap-break-word">{text}</span>
            </p>
          ))}
        </li>
      ))}
    </ul>
  </>
);

/** The query behind an answer. A model that may not see rows has only written it, and the person runs it. */
export function QueryCard({ query, answer }: { query: string; answer: Queried }) {
  const { project } = useEnvironment();
  const env = environmentOf(answer.branch);
  const client = useQueryClient();
  const [asked, setAsked] = useState(false);
  // It stays in this card. No message to the model holds anything of it.
  const own = useQuery({
    queryKey: ["assistant-query", project, env, query],
    queryFn: () => queryRead({ client, project, env }, query),
    enabled: asked,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  const blocked = useAllowed(project, env)("dataset:preview");
  const result = "result" in answer ? answer.result : own.data;
  return (
    <section className="overflow-hidden rounded-lg border bg-card text-sm shadow-xs" aria-label={t`Query`}>
      <div className="flex min-h-10 items-center justify-between gap-2 border-b px-3 py-1.5">
        <h2 className="min-w-0 truncate font-bold">
          <Trans>
            Query on <Name>{answer.branch}</Name>
          </Trans>
        </h2>
        <Link
          to="/projects/$project/query"
          params={{ project }}
          search={{ env, query }}
          // One that nobody has run yet waits for the person there as well.
          state={{ run: result !== undefined }}
          className="shrink-0 text-xs text-info-ink hover:underline"
        >
          <Trans>Open on the Query page</Trans>
        </Link>
      </div>
      <pre className="max-h-48 overflow-auto px-3 py-2 font-mono text-xs whitespace-pre-wrap">{query.trim()}</pre>
      {result && <Rows result={result} />}
      {!result && (
        <div className="space-y-2 border-t px-3 py-2.5">
          <p className="text-xs text-muted-foreground">
            <Trans>
              The model may not see rows, so it doesn't know the result. It won't get to know it when you run the query
              either.
            </Trans>
          </p>
          {own.error && <p className="text-xs wrap-break-word text-destructive-ink">{errorText(own.error)}</p>}
          <ActionButton
            size="sm"
            blocked={blocked}
            disabled={own.isFetching}
            onClick={() => (asked ? void own.refetch() : setAsked(true))}
          >
            {own.isFetching ? <Spinner /> : <PlayIcon />} <Trans>Run it</Trans>
          </ActionButton>
        </div>
      )}
    </section>
  );
}
