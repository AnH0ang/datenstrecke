import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { FolderKanbanIcon, PlayIcon, Table2Icon } from "lucide-react";
import { useMemo, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { NodeTile } from "@/entities/flow";
import { nodeListOptions, projectListOptions, runListOptions } from "@/shared/api";
import { ago } from "@/shared/lib/format";
import {
  type Command as Entry,
  shortcutKeys,
  useCommandRegistry,
  useCommands,
  useShortcuts,
} from "@/shared/lib/commands";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/shared/ui/command";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Kbd, KbdGroup } from "@/shared/ui/kbd";

const Keys = ({ shortcut }: { shortcut: string }) => (
  <KbdGroup className="ml-auto">
    {shortcutKeys(shortcut).map((key) => (
      <Kbd key={key}>{key}</Kbd>
    ))}
  </KbdGroup>
);

/** Real matches only: a word that starts with the text first, then one that contains it. */
const rank = (value: string, search: string, keywords: string[] = []) => {
  const text = `${value} ${keywords.join(" ")}`.toLowerCase();
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.every((word) => text.includes(word))) return 0;
  const starts = [text, ...text.split(/[\s_./:-]+/)];
  return words.every((word) => starts.some((part) => part.startsWith(word))) ? 1 : 0.5;
};

/** Actions of the page first, then the ways to go. */
const ORDER = ["Selection", "Flow", "View", "Branch", "Page", "Go to", "Help"];
const grouped = (commands: Entry[]) => {
  const groups = Map.groupBy(commands, (command) => command.group);
  const place = (name: string) => (ORDER.indexOf(name) + 1 || ORDER.length + 1) - 1;
  return Array.from(groups).toSorted(([a], [b]) => place(a) - place(b));
};

/**
 * One command bar for every route. Pages register what they can do, and objects are found by name:
 * a data node opens its page, a transform is selected in the flow.
 */
export function CommandBar() {
  const { commands, open, setOpen } = useCommandRegistry();
  const [help, setHelp] = useState(false);
  const [search, setSearch] = useState("");
  const { project, path, query, env, allowed } = useEnvironment();
  const navigate = useNavigate();
  useShortcuts();
  useCommands([
    { id: "command-bar", title: "Open the command bar", group: "Help", shortcut: "mod+k", run: () => setOpen(!open) },
    { id: "shortcuts", title: "Show keyboard shortcuts", group: "Help", shortcut: "?", run: () => setHelp(true) },
  ]);

  const { data: projects } = useQuery({ ...projectListOptions(), enabled: open });
  const { data: nodes } = useQuery({
    ...nodeListOptions({ path, query }),
    enabled: open && project !== "" && !allowed("dataset:read"),
  });
  const { data: runs } = useQuery({
    ...runListOptions({ path, query }),
    enabled: open && project !== "" && !allowed("run:read"),
  });

  const typed = search.trim().toLowerCase();
  const columns = useMemo(
    () =>
      typed.length < 2
        ? []
        : (nodes?.nodes ?? []).flatMap((node) =>
            node.columns
              .filter((column) => column.toLowerCase().includes(typed))
              .map((column) => ({ column, node: node.node })),
          ),
    [nodes, typed],
  );
  const run = (action: () => void) => () => {
    setOpen(false);
    setSearch("");
    // After the dialog has closed, so that focus lands where the action puts it.
    setTimeout(action, 0);
  };
  const listed = Object.values(commands).filter((command) => command.id !== "command-bar");
  const data = (nodes?.nodes ?? []).filter((node) => node.role === "data");
  const transforms = (nodes?.nodes ?? []).filter((node) => node.role === "transform");
  return (
    <>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogHeader className="sr-only">
          <DialogTitle>Command bar</DialogTitle>
          <DialogDescription>Find a page, an object or an action</DialogDescription>
        </DialogHeader>
        <DialogContent className="overflow-hidden p-0">
          <Command
            filter={rank}
            className="**:data-[slot=command-input-wrapper]:h-12 **:[[cmdk-group-heading]]:px-2 **:[[cmdk-group-heading]]:font-bold **:[[cmdk-group-heading]]:text-muted-foreground **:[[cmdk-group]]:px-2 [&_[cmdk-group]:not([hidden])_~[cmdk-group]]:pt-0 [&_[cmdk-input-wrapper]_svg]:h-5 [&_[cmdk-input-wrapper]_svg]:w-5 **:[[cmdk-input]]:h-12 **:[[cmdk-item]]:px-2 **:[[cmdk-item]]:py-3 [&_[cmdk-item]_svg]:h-5 [&_[cmdk-item]_svg]:w-5"
          >
            <CommandInput
              placeholder={project ? `Find in ${project}, or run an action…` : "Find a project, or run an action…"}
              value={search}
              onValueChange={setSearch}
            />
            <CommandList className="max-h-105">
              <CommandEmpty>Nothing found</CommandEmpty>
              {grouped(listed).map(([group, items]) => (
                <CommandGroup key={group} heading={group}>
                  {items.map((command) => (
                    <CommandItem
                      key={command.id}
                      value={`${command.title} ${command.id}`}
                      keywords={command.keywords ?? []}
                      disabled={Boolean(command.disabled)}
                      onSelect={run(command.run)}
                    >
                      {command.title}
                      {command.disabled ? (
                        <span className="ml-auto text-xs">{command.disabled}</span>
                      ) : (
                        command.shortcut && <Keys shortcut={command.shortcut} />
                      )}
                    </CommandItem>
                  ))}
                </CommandGroup>
              ))}
              {project && data.length > 0 && (
                <CommandGroup heading="Data">
                  {data.map((node) => (
                    <CommandItem
                      key={node.node}
                      value={`${node.node} data node ${node.kind} ${node.description}`}
                      onSelect={run(
                        () =>
                          void navigate({
                            to:
                              node.kind === "model"
                                ? "/projects/$project/models/$node"
                                : "/projects/$project/datasets/$node",
                            params: { project, node: node.node },
                            search: { env },
                          }),
                      )}
                    >
                      <NodeTile type={node.kind || "dataset"} className="size-6" />
                      <span className="font-mono text-[13px]">{node.node}</span>
                      <span className="ml-auto text-xs text-muted-foreground">{node.kind}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              {project && transforms.length > 0 && (
                <CommandGroup heading="Transforms">
                  {transforms.map((node) => (
                    <CommandItem
                      key={node.node}
                      value={`${node.node} transform ${node.type} ${node.description}`}
                      onSelect={run(
                        () =>
                          void navigate({
                            to: "/projects/$project",
                            params: { project },
                            search: { env, node: node.node, flow: node.flow },
                          }),
                      )}
                    >
                      <NodeTile type={node.type} className="size-6" />
                      <span className="font-mono text-[13px]">{node.node}</span>
                      <span className="ml-auto text-xs text-muted-foreground">{node.type}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              {columns.length > 0 && (
                <CommandGroup heading="Columns">
                  {columns.slice(0, 12).map(({ column, node }) => (
                    <CommandItem
                      key={`${node}.${column}`}
                      value={`column ${column} ${node}`}
                      onSelect={run(
                        () =>
                          void navigate({
                            to: "/projects/$project/datasets/$node",
                            params: { project, node },
                            search: { env },
                          }),
                      )}
                    >
                      <Table2Icon />
                      <span className="font-mono text-[13px]">{column}</span>
                      <span className="ml-auto font-mono text-xs text-muted-foreground">{node}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              {project && (runs?.results.length ?? 0) > 0 && (
                <CommandGroup heading="Recent runs">
                  {runs?.results.slice(0, 5).map((item) => (
                    <CommandItem
                      key={item.id}
                      value={`run ${item.id} ${item.status}`}
                      onSelect={run(
                        () =>
                          void navigate({
                            to: "/projects/$project/runs/$run",
                            params: { project, run: item.id },
                            search: { env },
                          }),
                      )}
                    >
                      <PlayIcon />
                      <span className="font-mono text-[13px]">{item.id.slice(-6)}</span> {item.status}
                      <span className="ml-auto text-xs text-muted-foreground">{ago(item.created_at)}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              <CommandGroup heading="Projects">
                {projects?.projects.map(({ slug, description }) => (
                  <CommandItem
                    key={slug}
                    value={`project ${slug} ${description}`}
                    onSelect={run(
                      () => void navigate({ to: "/projects/$project", params: { project: slug }, search: {} }),
                    )}
                  >
                    <FolderKanbanIcon />
                    <span className="font-mono text-[13px]">{slug}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </DialogContent>
      </Dialog>
      <Dialog open={help} onOpenChange={setHelp}>
        <DialogContent className="max-h-[80vh] overflow-auto">
          <DialogHeader>
            <DialogTitle>Keyboard shortcuts</DialogTitle>
            <DialogDescription>Single letters work while the canvas has the focus.</DialogDescription>
          </DialogHeader>
          {grouped(Object.values(commands).filter((command) => command.shortcut)).map(([group, items]) => (
            <div key={group} className="space-y-2">
              <h3 className="text-xs font-bold text-muted-foreground">{group}</h3>
              {items.map((command) => (
                <div key={command.id} className="flex items-center text-sm">
                  {command.title}
                  <Keys shortcut={command.shortcut ?? ""} />
                </div>
              ))}
            </div>
          ))}
        </DialogContent>
      </Dialog>
    </>
  );
}
