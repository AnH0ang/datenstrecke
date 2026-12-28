import { PlusIcon, XIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { columnKind, type Filter, filterReady, OPS, opsOf } from "@/entities/dataset";
import { Combobox, IconButton } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/shared/ui/select";

type Props = {
  filters: Filter[];
  onChange: (filters: Filter[]) => void;
  columns: { name: string; type: string }[];
};

/** The conditions that every row has to meet. They run on the server, so they wait for Apply or Enter. */
export function FilterBar({ filters, onChange, columns }: Props) {
  const [draft, setDraft] = useState(filters);
  useEffect(() => setDraft(filters), [filters]);
  const typeOf = (name: string) => columns.find((column) => column.name === name)?.type ?? "";
  const set = (at: number, change: Partial<Filter>) =>
    setDraft(draft.map((filter, index) => (index === at ? { ...filter, ...change } : filter)));
  const changed = JSON.stringify(draft) !== JSON.stringify(filters);
  const ready = draft.every((filter) => filterReady(filter, typeOf(filter.column)));
  const remove = (at: number) => {
    const left = draft.filter((_, index) => index !== at);
    setDraft(left);
    // One that was never applied leaves the rows as they are.
    if (left.every((filter) => filterReady(filter, typeOf(filter.column)))) onChange(left);
  };
  const first = columns[0];
  return (
    <form
      className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-b px-4 py-2"
      aria-label="Filters"
      onSubmit={(event) => {
        event.preventDefault();
        if (changed && ready) onChange(draft);
      }}
    >
      {draft.map((filter, index) => {
        const type = typeOf(filter.column);
        const kind = columnKind(type);
        return (
          // Filters have no name of their own, and only the last one can be added.
          // oxlint-disable-next-line react/no-array-index-key
          <div key={index} className="flex max-w-full flex-wrap items-center gap-1.5">
            <span className="w-9 text-xs text-muted-foreground">{index ? "and" : "where"}</span>
            <Combobox
              className="h-8 w-40"
              value={filter.column}
              options={columns.map((column) => ({ value: column.name, hint: column.type }))}
              onChange={(column) => {
                const ops = opsOf(typeOf(column));
                set(index, { column, op: ops.includes(filter.op) ? filter.op : (ops[0] ?? "eq") });
              }}
            />
            <Select value={filter.op} onValueChange={(op) => set(index, { op: op as Filter["op"] })}>
              <SelectTrigger size="sm" className="w-32" aria-label="Comparison">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {opsOf(type).map((op) => (
                  <SelectItem key={op} value={op}>
                    {OPS[op]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {!["null", "not_null"].includes(filter.op) &&
              (kind === "boolean" ? (
                <Select value={filter.value} onValueChange={(value) => set(index, { value })}>
                  <SelectTrigger size="sm" className="w-32" aria-label="Value">
                    <SelectValue placeholder="Choose…" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">true</SelectItem>
                    <SelectItem value="false">false</SelectItem>
                  </SelectContent>
                </Select>
              ) : (
                <Input
                  className="h-8 w-40 font-mono text-[0.8125rem]"
                  aria-label="Value"
                  placeholder={kind === "time" ? "2026-12-31" : kind === "number" ? "0" : "text"}
                  inputMode={kind === "number" ? "decimal" : "text"}
                  value={filter.value}
                  onChange={(event) => set(index, { value: event.target.value })}
                />
              ))}
            <IconButton label="Remove the filter" type="button" size="icon-xs" onClick={() => remove(index)}>
              <XIcon />
            </IconButton>
          </div>
        );
      })}
      <div className="flex items-center gap-2">
        <Button
          type="button"
          size="xs"
          variant="outline"
          disabled={!first}
          onClick={() =>
            first && setDraft([...draft, { column: first.name, op: opsOf(first.type)[0] ?? "eq", value: "" }])
          }
        >
          <PlusIcon /> Add a filter
        </Button>
        {changed && (
          <Button type="submit" size="xs" disabled={!ready}>
            Apply
          </Button>
        )}
      </div>
    </form>
  );
}
