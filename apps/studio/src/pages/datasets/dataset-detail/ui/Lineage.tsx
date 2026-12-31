import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { TriangleAlertIcon, XIcon } from "lucide-react";
import { type ReactNode, useMemo } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  type ColumnLineage,
  columnLineage,
  type FlowGraph,
  flowName,
  type Gap,
  type Hop,
  type Place,
  reach,
  useBranchGraph,
  useCheck,
  WHOLE,
} from "@/entities/flow";
import { graphGetOptions, type NodeGetOutput } from "@/shared/api";
import { word } from "@/shared/i18n";
import { Combobox, IconButton, Name, Problem } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Spinner } from "@datenstrecke/ui/components/spinner";
import { type CanvasCard, type CanvasEdge, FlowCanvas } from "@/widgets/flow-canvas";

type Props = {
  data: NodeGetOutput;
  columns: { name: string; type: string }[];
  /** The column that is followed. Without one, the whole dataset is. */
  column: string;
  onColumn: (column: string) => void;
};

/** What the dataset or one of its columns comes from, and what comes from it. */
export function Lineage({ data, columns, column, onColumn }: Props) {
  const own = data.state.node;
  const graph = useBranchGraph();
  const check = useCheck();
  const found = useMemo(
    () => (graph && check.data && column ? columnLineage(graph, { dataset: own, column }, check.data) : null),
    [graph, check.data, own, column],
  );
  // Beyond a gap, any dataset can have something of the column.
  const open = useMemo(
    () =>
      new Set([
        ...(found?.gapsBefore ?? []).flatMap(({ node }) => (graph ? [...reach(graph, node, "upstream")] : [])),
        ...(found?.gapsAfter ?? []).flatMap(({ node }) => (graph ? [...reach(graph, node, "downstream")] : [])),
      ]),
    [graph, found],
  );
  return (
    <div className="space-y-6">
      <Card className="gap-0 overflow-hidden py-0">
        <div className="flex min-h-12 flex-wrap items-center gap-3 border-b px-4 py-2">
          <Combobox
            className="h-8 w-64"
            label={t`Column to follow`}
            value={column}
            placeholder={t`Follow a column`}
            options={columns.map(({ name, type }) => ({ value: name, hint: type }))}
            onChange={onColumn}
          />
          {column && (
            <IconButton label={t`Show the whole dataset`} onClick={() => onColumn("")}>
              <XIcon />
            </IconButton>
          )}
          {column && !found && !check.error && <Spinner className="size-4" />}
          <span className="text-xs text-muted-foreground">
            {column
              ? found &&
                (open.size
                  ? t`What has nothing to do with the column is faded. Where that is not known, the state is yellow`
                  : t`What has nothing to do with the column is faded`)
              : t`Datasets that this one is made from, and datasets that are made from it`}
          </span>
        </div>
        {column && <Problem error={check.error} blocked={undefined} />}
        <LineageGraph data={data} column={column} found={found} open={open} />
      </Card>
      {found && (
        <div className="grid items-start gap-6 lg:grid-cols-3">
          <Hops
            title={t`Comes from`}
            graph={graph}
            hops={found.before}
            gaps={found.gapsBefore}
            nothing={
              data.state.transform ? (
                <Trans>
                  <Name>{data.state.transform}</Name> makes it without another column, such as a count or a fixed value.
                </Trans>
              ) : (
                t`It is read from its source, so it starts here.`
              )
            }
          />
          <Hops
            title={t`Goes into`}
            graph={graph}
            hops={found.after}
            gaps={found.gapsAfter}
            nothing={t`No other dataset has it.`}
          />
          <Uses found={found} />
        </div>
      )}
    </div>
  );
}

type GraphProps = { data: NodeGetOutput; column: string; found: ColumnLineage | null; open: Set<string> };

function LineageGraph({ data, column, found, open }: GraphProps) {
  const { project, env, path, branch } = useEnvironment();
  const navigate = useNavigate();
  const { data: graph } = useQuery(graphGetOptions({ path, query: { ref: branch } }));
  const own = data.state.node;
  const wanted = new Set([own, ...data.upstream, ...data.downstream]);
  const byName = new Map((graph?.nodes ?? []).map((node) => [node.node, node]));
  const nodes = (graph?.nodes ?? []).filter((node) => node.role === "dataset" && wanted.has(node.node));
  // Which columns of each dataset the chosen one comes from or goes into.
  const passed = Map.groupBy([...(found?.before ?? []), ...(found?.after ?? [])], (hop) => hop.dataset);
  const links = new Set(found?.links.map((link) => link.join("\n")));
  // A dataset comes from what the transform that writes it reads.
  const edges: CanvasEdge[] = nodes.flatMap((node) =>
    node.needs
      .flatMap((transform) => byName.get(transform)?.needs ?? [])
      .filter((read, index, all) => wanted.has(read) && all.indexOf(read) === index)
      .map((read) => ({
        source: read,
        target: node.node,
        port: "",
        side: "out",
        kind: byName.get(read)?.kind,
        active: links.has(`${read}\n${node.node}`),
      })),
  );
  const written = new Set(edges.map((edge) => edge.target));
  const cards: CanvasCard[] = nodes.map((node) => {
    const hops = passed.get(node.node);
    const names = node.node === own && column ? [column] : (hops?.map((hop) => hop.column).filter(Boolean) ?? []);
    const guess = Boolean(found) && node.node !== own && !hops && open.has(node.node);
    const place = guess
      ? t`Not known`
      : node.node === own
        ? t`This ${word(data.state.kind || "table")}`
        : data.upstream.includes(node.node)
          ? t`Upstream`
          : t`Downstream`;
    return {
      id: node.node,
      role: "dataset",
      title: node.node,
      type: node.kind || "table",
      detail: t`${word(node.kind || "table")} in ${flowName(node.flow)}`,
      state:
        names.length > 2 ? plural(names.length, { one: "# column", other: "# columns" }) : names.join(", ") || place,
      tone: node.node === own || hops ? "info" : guess ? "warning" : "neutral",
      reason: guess
        ? t`Nobody can tell from here whether it has something of the column`
        : names.join(", ") || node.description,
      written: written.has(node.node),
      dimmed: Boolean(found) && node.node !== own && !hops && !guess,
    };
  });
  return (
    <div className="h-112">
      <FlowCanvas
        graphId={`lineage:${own}`}
        cards={cards}
        edges={edges}
        selected={[own]}
        minimap={false}
        onSelect={(ids) => {
          const next = nodes.find((node) => ids.includes(node.node) && node.node !== own);
          if (!next) return;
          const params = { project, node: next.node };
          if (next.kind === "model") void navigate({ to: "/projects/$project/models/$node", params, search: { env } });
          else void navigate({ to: "/projects/$project/datasets/$node", params, search: { env } });
        }}
      />
    </div>
  );
}

type HopsProps = { title: string; graph: FlowGraph | undefined; hops: Hop[]; gaps: Gap[]; nothing: ReactNode };

function Hops({ title, graph, hops, gaps, nothing }: HopsProps) {
  const { project, env } = useEnvironment();
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          {title} {hops.length > 0 && <span className="text-xs font-normal text-muted-foreground">{hops.length}</span>}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 px-5 text-sm">
        {hops.length > 0 ? (
          <ul className="max-h-96 divide-y divide-border/20 overflow-y-auto border-y border-border/20">
            {hops.map((hop) => (
              <li key={`${hop.dataset} ${hop.column}`} className="space-y-0.5 py-2">
                <div className="flex items-center gap-2">
                  {hop.column === WHOLE ? (
                    <Link
                      to={
                        graph?.byName[hop.dataset]?.kind === "model"
                          ? "/projects/$project/models/$node"
                          : "/projects/$project/datasets/$node"
                      }
                      params={{ project, node: hop.dataset }}
                      search={{ env }}
                      className="truncate font-mono text-[0.8125rem] text-info-ink hover:underline"
                    >
                      {hop.dataset}
                    </Link>
                  ) : (
                    <Link
                      to="/projects/$project/datasets/$node"
                      params={{ project, node: hop.dataset }}
                      search={{ env, tab: "lineage", column: hop.column }}
                      className="min-w-0 font-mono text-[0.8125rem] wrap-break-word text-info-ink hover:underline"
                    >
                      {hop.dataset}.<span className="font-bold">{hop.column}</span>
                    </Link>
                  )}
                  {hop.trace === "made" && hop.column !== WHOLE && (
                    <Badge variant="outline" className="ml-auto font-normal">
                      <Trans>computed</Trans>
                    </Badge>
                  )}
                </div>
                <Places node={hop.via} places={hop.places} />
              </li>
            ))}
          </ul>
        ) : (
          !gaps.length && <p className="text-muted-foreground">{nothing}</p>
        )}
        <Gaps gaps={gaps} />
      </CardContent>
    </Card>
  );
}

function Uses({ found }: { found: ColumnLineage }) {
  const uses = Map.groupBy(found.uses, (use) => use.node);
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Used by</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>Every transform and every check that names it, or what was made of it</Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5 text-sm">
        {uses.size ? (
          <ul className="max-h-96 divide-y divide-border/20 overflow-y-auto border-y border-border/20">
            {[...uses].map(([node, items]) => (
              <li key={node} className="py-2">
                <Places node={node} places={items.flatMap((item) => item.places)} strong />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">
            <Trans>No transform and no check names it.</Trans>
          </p>
        )}
      </CardContent>
    </Card>
  );
}

/** A transform, with where it names the column. */
function Places({ node, places, strong }: { node: string; places: Place[]; strong?: boolean }) {
  const { project, env } = useEnvironment();
  return (
    <div className="text-xs text-muted-foreground">
      {!strong && <Trans>through</Trans>}{" "}
      <Link
        to="/projects/$project"
        params={{ project }}
        search={{ env, node }}
        className={strong ? "font-mono text-[0.8125rem] text-info-ink hover:underline" : "font-mono hover:underline"}
      >
        {node}
      </Link>
      <ul>
        {places.map(({ label, text }) => (
          <li key={`${label} ${text}`} className="truncate" title={text}>
            {label}: <span className="font-mono">{text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Where nobody can tell from here how it goes on. */
const Gaps = ({ gaps }: { gaps: Gap[] }) =>
  gaps.length > 0 && (
    <ul className="space-y-2">
      {gaps.map(({ node, message }) => (
        <li key={`${node} ${message}`} className="flex gap-2 text-xs">
          <TriangleAlertIcon className="mt-0.5 size-3.5 shrink-0 text-warning-ink" />
          <span>
            <Trans>
              Not known past <Name>{node}</Name>. {message}.
            </Trans>
          </span>
        </li>
      ))}
    </ul>
  );
