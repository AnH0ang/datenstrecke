/** Small controls that the forms of datasets, transforms and ops are made of. */
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { PlusIcon, XIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { DATA, type Kind, NodeIcon, useFlowGraph } from "@/entities/flow";
import { word } from "@/shared/i18n";
import { Combobox, IconButton } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@datenstrecke/ui/components/command";
import { Input } from "@datenstrecke/ui/components/input";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";

import { type ColumnInfo } from "../model/context";
import { textOf } from "@/shared/lib/text";

export type Common = { disabled?: boolean | undefined; invalid?: boolean | undefined; id?: string | undefined };

/** A dataset of the project, of the kind that the place asks for. */
export function DataSelect({
  value,
  onChange,
  kind,
  except = [],
  placeholder = t`Choose a dataset`,
  ...common
}: Common & {
  value: string;
  onChange: (value: string) => void;
  kind?: Kind | null | undefined;
  /** Datasets that cannot be chosen, such as the ones that the transform itself writes. */
  except?: string[] | undefined;
  placeholder?: string;
}) {
  const graph = useFlowGraph();
  const options = graph.nodes
    .filter((node) => node.role === "dataset" && !except.includes(node.name) && (!kind || node.kind === kind))
    .map((node) => ({
      value: node.name,
      hint: node.writer ? t`from ${node.writer.name}` : textOf(node.value.connection ?? node.value.dataset, node.kind),
      icon: <NodeIcon type={node.kind} className="size-3.5 opacity-60" />,
    }));
  return <Combobox value={value} onChange={onChange} options={options} placeholder={placeholder} {...common} />;
}

/**
 * An input of the transform, chosen by the dataset that it reads. An op names a port, never a dataset,
 * so a dataset that is not an input yet becomes one first.
 */
export function PortSelect({
  value,
  onChange,
  ports,
  onWire,
  except,
  ...common
}: Common & {
  value: string;
  onChange: (port: string) => void;
  /** The inputs of the transform: port to dataset. */
  ports: Record<string, string>;
  /** Makes a dataset an input and returns its port. */
  onWire: (data: string) => string;
  except?: string[] | undefined;
}) {
  return (
    <DataSelect
      value={ports[value] ?? value}
      kind="table"
      except={except}
      placeholder={t`Choose a dataset`}
      onChange={(data) => {
        // The rows that the steps start from come in through `data`. A join reads another port, also of the same dataset.
        const known = Object.entries(ports).find(([port, wired]) => wired === data && port !== DATA);
        onChange(known ? known[0] : onWire(data));
      }}
      {...common}
    />
  );
}

export function ColumnSelect({
  value,
  onChange,
  columns,
  placeholder = t`Choose a column`,
  ...common
}: Common & {
  value: string;
  onChange: (value: string) => void;
  columns: ColumnInfo[];
  placeholder?: string;
  label?: string;
}) {
  return (
    <Combobox
      free
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      options={columns.map((column) => ({ value: column.name, hint: column.type }))}
      {...common}
    />
  );
}

/** Several columns, in the order in which they were chosen. */
export function ColumnsSelect({
  value,
  onChange,
  columns,
  noun = "column",
  placeholder = t`Add a ${word(noun)}`,
  onOpen,
  disabled,
  id,
}: Common & {
  value: string[];
  onChange: (value: string[]) => void;
  columns: ColumnInfo[];
  /** What is chosen, when it is not columns. Values that are not in the list are nothing to worry about. */
  noun?: string;
  placeholder?: string;
  onOpen?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const known = new Set(columns.map((column) => column.name));
  const strange = (name: string) => noun === "column" && known.size > 0 && !known.has(name);
  const toggle = (name: string) =>
    onChange(value.includes(name) ? value.filter((item) => item !== name) : [...value, name]);
  const left = columns.filter((column) => !value.includes(column.name));
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {value.map((name) => (
        <Badge
          key={name}
          variant="secondary"
          className={cn("gap-1 font-mono font-normal", strange(name) && "text-destructive-ink")}
        >
          {name}
          {!disabled && (
            <button
              type="button"
              aria-label={t`Remove ${name}`}
              className="-mr-0.5 opacity-60 hover:opacity-100"
              onClick={() => toggle(name)}
            >
              <XIcon className="size-3" />
            </button>
          )}
        </Badge>
      ))}
      {!disabled && (
        <Popover
          open={open}
          onOpenChange={(next) => {
            setOpen(next);
            if (next) onOpen?.();
          }}
        >
          <PopoverTrigger asChild>
            <Button id={id} type="button" variant="outline" size="xs" className="text-muted-foreground">
              <PlusIcon /> {placeholder}
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-64 p-0" align="start">
            <Command>
              <CommandInput placeholder={t`Find a ${word(noun)}…`} value={search} onValueChange={setSearch} />
              <CommandList>
                <CommandEmpty>
                  <Trans>No {word(noun)} left</Trans>
                </CommandEmpty>
                <CommandGroup>
                  {left.length > 1 && !search && noun !== "tag" && (
                    <CommandItem onSelect={() => onChange([...value, ...left.map((column) => column.name)])}>
                      <Trans>Add all {left.length}</Trans>
                    </CommandItem>
                  )}
                  {left.map((column) => (
                    <CommandItem key={column.name} value={column.name} onSelect={() => toggle(column.name)}>
                      <span className="truncate font-mono text-[0.8125rem]">{column.name}</span>
                      <span className="ml-auto text-xs text-muted-foreground">{column.type}</span>
                    </CommandItem>
                  ))}
                  {search && !known.has(search) && (
                    <CommandItem value={search} onSelect={() => toggle(search)}>
                      <Trans>
                        Use <span className="font-mono text-[0.8125rem]">{search}</span>
                      </Trans>
                    </CommandItem>
                  )}
                </CommandGroup>
              </CommandList>
            </Command>
          </PopoverContent>
        </Popover>
      )}
    </div>
  );
}

/** Text that is written to the file when the field is left or Enter is pressed. */
export function TextInput({
  value,
  onCommit,
  className,
  ...props
}: Common & {
  value: string;
  onCommit: (value: string) => void;
  className?: string;
  placeholder?: string;
  type?: string;
  "aria-label"?: string;
}) {
  const { invalid, ...rest } = props;
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    if (draft !== null && draft !== value) onCommit(draft);
    setDraft(null);
  };
  return (
    <Input
      {...rest}
      aria-invalid={invalid}
      className={cn("font-mono text-[0.8125rem] md:text-[0.8125rem]", className)}
      value={draft ?? value}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key !== "Enter") return;
        // It ends the text, and does not send a form around it.
        event.preventDefault();
        commit();
      }}
    />
  );
}

export function Choice({
  value,
  options,
  onChange,
  disabled,
  id,
  className,
  invalid,
  label,
}: Common & {
  value: string;
  options: (string | { value: string; label: string })[];
  onChange: (value: string) => void;
  className?: string;
  /** Its name, where no label of a field points to it. */
  label?: string;
}) {
  return (
    <Select value={value} onValueChange={onChange} disabled={disabled ?? false}>
      <SelectTrigger id={id} aria-label={label} className={cn("w-full", className)} aria-invalid={invalid}>
        <SelectValue placeholder={t`Choose…`} />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => {
          const item = typeof option === "string" ? { value: option, label: option.replaceAll("_", " ") } : option;
          return (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          );
        })}
      </SelectContent>
    </Select>
  );
}

type RowsProps<T> = {
  /** Entries in the order of the file. Keys are kept as typed, also while they are not unique yet. */
  entries: [string, T][];
  onChange: (entries: [string, T][]) => void;
  add: string;
  fresh: () => [string, T];
  row: (entry: [string, T], update: (entry: [string, T]) => void, index: number) => ReactNode;
  below?: (entry: [string, T], index: number) => ReactNode;
  disabled?: boolean | undefined;
};

/** Rows that can be added and removed: names with expressions, options, renamed columns. */
export function Rows<T>({ entries, onChange, add, fresh, row, below, disabled }: RowsProps<T>) {
  return (
    <div className="space-y-2">
      {entries.map((entry, index) => (
        <div key={index} className="space-y-1">
          <div className="flex items-start gap-2">
            {row(entry, (next) => onChange(entries.map((item, at) => (at === index ? next : item))), index)}
            {!disabled && (
              <IconButton
                label={t`Remove`}
                type="button"
                // As tall as the fields beside it.
                size="icon"
                onClick={() => onChange(entries.filter((_, at) => at !== index))}
              >
                <XIcon />
              </IconButton>
            )}
          </div>
          {below?.(entry, index)}
        </div>
      ))}
      {!disabled && (
        <Button type="button" variant="outline" size="sm" onClick={() => onChange([...entries, fresh()])}>
          <PlusIcon /> {add}
        </Button>
      )}
    </div>
  );
}

/** A value as YAML would read it: numbers and booleans are not texts. */
export function valueParse(text: string): unknown {
  const trimmed = text.trim();
  if (trimmed === "true" || trimmed === "false") return trimmed === "true";
  if (trimmed === "null" || trimmed === "") return trimmed === "" ? "" : null;
  if (/^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(trimmed)) return Number(trimmed);
  if (/^[[{]/.test(trimmed)) {
    try {
      return JSON.parse(trimmed.replaceAll("'", '"')) as unknown;
    } catch {
      return text;
    }
  }
  return text;
}

export const valueShow = (value: unknown): string =>
  typeof value === "string" ? value : value === undefined ? "" : JSON.stringify(value);

/** A duplicate name gets its place in the mapping only once it is unique. */
export const toMapping = <T,>(entries: [string, T][]): Record<string, T> => Object.fromEntries(entries);
