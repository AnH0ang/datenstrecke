import { t } from "@lingui/core/macro";
import { useNavigate } from "@tanstack/react-router";
import { PresentationIcon, Table2Icon, WorkflowIcon } from "lucide-react";

import { TrustBadge } from "@/entities/dataset";
import { flowName, NodeTile } from "@/entities/flow";
import type { CatalogEntry } from "@/shared/api";
import { MarkdownLine } from "@/shared/kit";
import { CommandGroup, CommandItem } from "@datenstrecke/ui/components/command";

const GROUPS = [
  { title: t`Datasets`, kinds: ["table", "evaluation"] },
  { title: t`Models`, kinds: ["model"] },
  { title: t`Reports`, kinds: ["report"] },
  { title: t`Flows`, kinds: ["flow"] },
  { title: t`Columns`, kinds: ["column"] },
];

type Props = {
  entries: CatalogEntry[];
  /** What was searched for. The server knows best what fits, so the bar keeps all of it. */
  text: string;
  /** The project that is open. What it holds is listed from its branch already, all but its flows and its reports. */
  project: string;
  /** Closes the bar before something is done. */
  run: (action: () => void) => () => void;
};

/** What the other projects hold on main, by kind. */
export function CatalogGroups({ entries, text, project, run }: Props) {
  const navigate = useNavigate();
  const open = (entry: CatalogEntry) => {
    const params = { project: entry.project };
    if (entry.kind === "flow") return navigate({ to: "/projects/$project", params, search: { flow: entry.name } });
    if (entry.kind === "report")
      return navigate({
        to: "/projects/$project/reports/$report",
        params: { ...params, report: entry.name },
        search: {},
      });
    return navigate({
      to: entry.kind === "model" ? "/projects/$project/models/$node" : "/projects/$project/datasets/$node",
      params: { ...params, node: entry.dataset || entry.name },
      search: {},
    });
  };
  return GROUPS.map(({ title, kinds }) => {
    const own = title === "Flows" || title === "Reports";
    const shown = entries.filter((entry) => kinds.includes(entry.kind) && (own || entry.project !== project));
    if (!shown.length) return null;
    return (
      <CommandGroup key={title} heading={project && !own ? t`${title} of other projects` : title}>
        {shown.map((entry) => (
          <CommandItem
            key={`${entry.project} ${entry.dataset} ${entry.name}`}
            value={`${title} ${entry.project} ${entry.dataset} ${entry.name} ${entry.description} ${entry.owner} ${entry.tags.join(" ")}`}
            keywords={[text]}
            onSelect={run(() => void open(entry))}
          >
            {entry.kind === "flow" ? (
              <WorkflowIcon />
            ) : entry.kind === "report" ? (
              <PresentationIcon />
            ) : entry.kind === "column" ? (
              <Table2Icon />
            ) : (
              <NodeTile type={entry.kind} className="size-6" />
            )}
            <span className="shrink-0 font-mono text-[0.8125rem]">
              {entry.kind === "flow" ? flowName(entry.name) : entry.name}
            </span>
            <TrustBadge trust={entry.trust} />
            <span className="min-w-0 truncate text-xs text-muted-foreground">
              <MarkdownLine text={entry.description} />
            </span>
            <span className="ml-auto max-w-1/2 shrink-0 truncate pl-2 font-mono text-xs text-muted-foreground">
              {entry.project}
              {entry.dataset && ` / ${entry.dataset}`}
            </span>
          </CommandItem>
        ))}
      </CommandGroup>
    );
  });
}
