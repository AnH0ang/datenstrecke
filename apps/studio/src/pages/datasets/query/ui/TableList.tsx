import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { ChevronRightIcon, SearchIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { typeShort } from "@/entities/dataset";
import { useEnvironment } from "@/entities/environment";
import { NodeIcon, useCheck } from "@/entities/flow";
import { nodeListOptions } from "@/shared/api";
import { ErrorState, Loading } from "@/shared/kit";
import { Card } from "@datenstrecke/ui/components/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";

export type Source = { name: string; columns: { name: string; type: string }[] };

/** The tables of the environment with their columns. Those of a dataset without a snapshot come from the check. */
export function useSources() {
  const { path, query } = useEnvironment();
  const { data, error } = useQuery(nodeListOptions({ path, query }));
  const { data: check } = useCheck();
  const sources = useMemo(
    () =>
      data?.nodes
        .filter((node) => node.role === "dataset" && node.kind === "table")
        .map((node): Source => {
          const types = check?.schemas[node.node] ?? {};
          const names = node.columns.length ? node.columns : Object.keys(types);
          return { name: node.node, columns: names.map((name) => ({ name, type: types[name] ?? "" })) };
        }),
    [data, check],
  );
  return { data: sources, error };
}

type Props = { sources: ReturnType<typeof useSources>; onInsert: (name: string) => void };

/** What a query can read. A click puts the name into the text. */
export function TableList({ sources: { data, error }, onInsert }: Props) {
  const [search, setSearch] = useState("");
  const typed = search.trim().toLowerCase();
  const shown = data?.filter(
    ({ name, columns }) =>
      name.toLowerCase().includes(typed) || columns.some((column) => column.name.toLowerCase().includes(typed)),
  );
  return (
    <Card className="max-h-64 gap-0 overflow-hidden py-0 lg:max-h-180">
      <InputGroup className="rounded-none border-0 border-b shadow-none">
        <InputGroupAddon>
          <SearchIcon />
        </InputGroupAddon>
        <InputGroupInput
          placeholder={t`Dataset or column`}
          aria-label={t`Search datasets`}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </InputGroup>
      <div className="min-h-0 overflow-y-auto p-2">
        {error ? <ErrorState error={error} /> : !shown && <Loading rows={5} />}
        {shown?.length === 0 && (
          <p className="p-4 text-center text-sm text-muted-foreground">
            <Trans>Nothing found</Trans>
          </p>
        )}
        {shown?.map(({ name, columns }) => (
          <Collapsible key={name} className="group/table">
            <div className="flex items-center rounded-sm hover:bg-accent">
              <CollapsibleTrigger className="p-1.5" aria-label={t`Columns of ${name}`}>
                <ChevronRightIcon className="size-3.5 transition-transform group-data-[state=open]/table:rotate-90" />
              </CollapsibleTrigger>
              <button
                type="button"
                className="flex min-w-0 flex-1 items-center gap-1.5 py-1 pr-2 text-left font-mono text-[0.8125rem]"
                title={t`Insert ${name}`}
                onClick={() => onInsert(name)}
              >
                <NodeIcon type="table" className="size-3.5 shrink-0 opacity-60" />
                <span className="truncate">{name}</span>
              </button>
            </div>
            <CollapsibleContent>
              <ul className="mb-1 ml-3 border-l pl-2">
                {columns.map((column) => (
                  <li key={column.name}>
                    <button
                      type="button"
                      className="flex w-full items-baseline gap-2 rounded-sm px-1.5 py-0.5 text-left hover:bg-accent"
                      title={t`Insert ${column.name}`}
                      onClick={() => onInsert(column.name)}
                    >
                      <span className="truncate font-mono text-xs">{column.name}</span>
                      <span className="ml-auto shrink-0 text-[0.6875rem] text-muted-foreground">
                        {typeShort(column.type)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </CollapsibleContent>
          </Collapsible>
        ))}
      </div>
    </Card>
  );
}
