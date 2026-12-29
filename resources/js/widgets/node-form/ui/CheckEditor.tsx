import { PlusIcon, SparklesIcon, Trash2Icon } from "lucide-react";
import { Fragment, type ReactNode } from "react";

import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { Combobox, IconButton } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";

import { useFlowGraph } from "@/entities/flow";
import { type ColumnInfo, isTime } from "../model/context";
import { useMetrics } from "../model/schema";
import { ExpressionInput } from "./ExpressionInput";
import { Choice, ColumnSelect, ColumnsSelect, Rows, TextInput, toMapping, valueParse, valueShow } from "./inputs";
import { textOf } from "@/shared/lib/text";

const TYPES: Record<string, { title: string; hint: string; start: unknown; models?: boolean }> = {
  not_null: { title: "No nulls", hint: "Listed columns have a value in every row", start: [] },
  unique: { title: "Unique key", hint: "Listed columns identify each row", start: [] },
  expr: { title: "Rule", hint: "An expression is true for every row", start: "" },
  share: {
    title: "Expected share",
    hint: "An expression is true for a share of the rows of a segment",
    start: { where: "", expr: "", min: 0.9 },
  },
  accepted_values: { title: "Accepted values", hint: "A column holds only listed values", start: {} },
  row_count: { title: "Row count", hint: "The number of rows is within bounds", start: { min: 1 } },
  freshness: { title: "Freshness", hint: "The newest value is recent enough", start: { column: "", max_age: "2d" } },
  schema: { title: "Schema contract", hint: "Columns and types match a pinned contract", start: {} },
  metric: { title: "Metric", hint: "A model metric meets a bound", start: { name: "roc_auc", min: 0.7 }, models: true },
  drift: {
    title: "Drift",
    hint: "A distribution stays close to a reference",
    start: { against: "previous", max_psi: 0.2 },
  },
  approval: { title: "Approval", hint: "A person approves the snapshot", start: "prod" },
};

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);
const keyOf = (check: Value) => Object.keys(check).find((key) => key !== "severity") ?? "";
const amount = (text: string) => (text.trim() === "" ? undefined : Number(text));
const cleaned = (value: Value) => Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined));

type Props = {
  checks: Value[];
  onChange: (checks: Value[]) => void;
  columns: ColumnInfo[];
  /** What the dataset holds. A model and an evaluation are checked by their metrics. */
  kind: string;
  errors: Diagnostic[];
  variables: string[];
  disabled?: boolean | undefined;
};

/** The checks of a dataset. This is the only place where they are edited. */
export function CheckEditor({ checks, onChange, columns, kind, errors, variables, disabled }: Props) {
  const graph = useFlowGraph();
  const metrics = useMetrics();
  const measured = kind === "model" || kind === "evaluation";
  const offered = Object.entries(TYPES).filter(([key, item]) =>
    measured ? item.models || key === "approval" : !item.models,
  );
  const replace = (index: number, check: Value) => onChange(checks.map((item, at) => (at === index ? check : item)));

  const body = (check: Value, set: (value: unknown) => void): ReactNode => {
    const key = keyOf(check);
    const value = check[key];
    const inner = (typeof value === "object" && value !== null ? value : {}) as Value;
    const shared = { disabled };
    switch (key) {
      case "not_null":
      case "unique":
        return <ColumnsSelect value={list(value)} onChange={set} columns={columns} {...shared} />;
      case "expr":
        return (
          <ExpressionInput
            value={String(value)}
            onChange={set}
            columns={columns}
            variables={variables}
            placeholder="amount >= 0"
            {...shared}
          />
        );
      case "share": {
        const expression = (name: "where" | "expr", placeholder: string) => (
          <ExpressionInput
            value={textOf(inner[name])}
            onChange={(next) => {
              const { [name]: _, ...rest } = inner;
              // An empty segment is every row, and needs no entry.
              set(next || name === "expr" ? { ...inner, [name]: next } : rest);
            }}
            columns={columns}
            variables={variables}
            placeholder={placeholder}
            {...shared}
          />
        );
        return (
          <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-2 text-sm">
            <span>Of the rows with</span>
            {expression("where", "plan = 'free' (empty is every row)")}
            <span>expect that</span>
            {expression("expr", "prediction = 'urgent'")}
            {(["min", "max"] as const).map((name) => (
              <Fragment key={name}>
                <span>{name === "min" ? "for at least" : "and at most"}</span>
                <TextInput
                  type="number"
                  value={valueShow(inner[name])}
                  onCommit={(next) => set(cleaned({ ...inner, [name]: amount(next) }))}
                  placeholder={name === "min" ? "0.9 of them" : "1"}
                  aria-label={name === "min" ? "Smallest share" : "Largest share"}
                  {...shared}
                />
              </Fragment>
            ))}
          </div>
        );
      }
      case "accepted_values":
        return (
          <Rows
            entries={Object.entries(inner)}
            onChange={(entries) => set(toMapping(entries))}
            add="Add a column"
            fresh={() => ["", []]}
            disabled={disabled}
            row={([column, values], update) => (
              <>
                <ColumnSelect
                  value={column}
                  onChange={(next) => update([next, values])}
                  columns={columns}
                  {...shared}
                />
                <TextInput
                  value={list(values).join(", ")}
                  onCommit={(next) =>
                    update([
                      column,
                      next
                        .split(",")
                        .map((item) => valueParse(item.trim()))
                        .filter((item) => item !== ""),
                    ])
                  }
                  placeholder="free, basic, pro"
                  {...shared}
                />
              </>
            )}
          />
        );
      case "row_count":
        return (
          <div className="flex items-center gap-2 text-sm whitespace-nowrap">
            at least{" "}
            <TextInput
              type="number"
              value={valueShow(inner.min)}
              onCommit={(next) => set(cleaned({ ...inner, min: amount(next) }))}
              {...shared}
            />
            at most{" "}
            <TextInput
              type="number"
              value={valueShow(inner.max)}
              onCommit={(next) => set(cleaned({ ...inner, max: amount(next) }))}
              {...shared}
            />
          </div>
        );
      case "freshness":
        return (
          <div className="flex items-center gap-2 text-sm whitespace-nowrap">
            <ColumnSelect
              value={textOf(inner.column)}
              onChange={(column) => set({ ...inner, column })}
              columns={columns.filter((column) => isTime(column.type))}
              {...shared}
            />
            within{" "}
            <TextInput
              value={textOf(inner.max_age)}
              onCommit={(max_age) => set({ ...inner, max_age })}
              className="w-24"
              {...shared}
            />
          </div>
        );
      case "schema":
        return (
          <div className="space-y-2">
            <Rows
              entries={Object.entries(inner)}
              onChange={(entries) => set(toMapping(entries))}
              add="Add a column"
              fresh={() => ["", "String"]}
              disabled={disabled}
              row={([column, name], update) => (
                <>
                  <ColumnSelect
                    value={column}
                    onChange={(next) => update([next, columns.find((item) => item.name === next)?.type ?? name])}
                    columns={columns}
                    {...shared}
                  />
                  <TextInput value={String(name)} onCommit={(next) => update([column, next])} {...shared} />
                </>
              )}
            />
            {!disabled && columns.length > 0 && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => set(Object.fromEntries(columns.map((column) => [column.name, column.type])))}
              >
                <SparklesIcon /> Pin the current schema
              </Button>
            )}
          </div>
        );
      case "metric":
        return (
          <div className="grid grid-cols-3 gap-2 text-sm">
            <Combobox
              free
              value={textOf(inner.name)}
              // An evaluation can have more, such as parity_gender from its fairness report.
              options={[...metrics, ...(kind === "evaluation" ? ["profit"] : [])].map((name) => ({ value: name }))}
              onChange={(name) => set({ ...inner, name })}
              {...shared}
            />
            <TextInput
              type="number"
              placeholder="min"
              value={valueShow(inner.min)}
              onCommit={(next) => set(cleaned({ ...inner, min: amount(next) }))}
              aria-label="Smallest value"
              {...shared}
            />
            <TextInput
              type="number"
              placeholder="min change"
              value={valueShow(inner.min_delta)}
              onCommit={(next) => set(cleaned({ ...inner, min_delta: amount(next) }))}
              aria-label="Smallest change against the current version"
              {...shared}
            />
          </div>
        );
      case "drift":
        return (
          <div className="flex items-center gap-2 text-sm whitespace-nowrap">
            <Choice
              value={textOf(inner.against, "previous")}
              options={[
                { value: "previous", label: "previous snapshot" },
                ...graph.nodes
                  .filter((node) => node.kind === "model")
                  .map((node) => ({ value: node.name, label: `training data of ${node.name}` })),
              ]}
              onChange={(against) => set({ ...inner, against })}
              {...shared}
            />
            PSI ≤{" "}
            <TextInput
              type="number"
              value={valueShow(inner.max_psi ?? 0.2)}
              onCommit={(next) => set({ ...inner, max_psi: Number(next) || 0.2 })}
              className="w-20"
              {...shared}
            />
          </div>
        );
      case "approval":
        return <TextInput value={String(value)} onCommit={set} placeholder="prod" {...shared} />;
      default:
        return <p className="text-sm text-muted-foreground">Edit this check as YAML.</p>;
    }
  };

  return (
    <div className="space-y-4">
      {checks.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No checks yet. A check must pass before a new snapshot becomes current.
        </p>
      )}
      {checks.map((check, index) => {
        const key = keyOf(check);
        const own = errors.filter((item) => item.field.startsWith(`checks.${index}`));
        return (
          <div key={index} className="space-y-2 rounded-lg border bg-secondary-background p-3">
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold" title={TYPES[key]?.hint}>
                {TYPES[key]?.title ?? key}
              </span>
              <Choice
                className="ml-auto h-8 w-32"
                value={textOf(check.severity, "error")}
                options={[
                  { value: "error", label: "blocks" },
                  { value: "warn", label: "only warns" },
                ]}
                onChange={(severity) =>
                  replace(index, severity === "warn" ? { [key]: check[key], severity } : { [key]: check[key] })
                }
                disabled={disabled}
              />
              {!disabled && (
                <IconButton
                  label="Remove the check"
                  type="button"
                  onClick={() => onChange(checks.filter((_, at) => at !== index))}
                >
                  <Trash2Icon />
                </IconButton>
              )}
            </div>
            {body(check, (value) => replace(index, { ...check, [key]: value }))}
            {own.map((item) => (
              <p key={item.message} className="text-sm text-destructive-ink" role="alert">
                {item.message}
              </p>
            ))}
          </div>
        );
      })}
      {!disabled && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button type="button" variant="outline" size="sm">
              <PlusIcon /> Add check
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-72">
            {offered.map(([key, item]) => (
              <DropdownMenuItem key={key} onSelect={() => onChange([...checks, { [key]: item.start }])}>
                <div>
                  <div>{item.title}</div>
                  <div className="text-xs text-muted-foreground">{item.hint}</div>
                </div>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  );
}
