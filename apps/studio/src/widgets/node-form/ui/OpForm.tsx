import { Button } from "@datenstrecke/ui/components/button";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";
import { ArrowDownIcon, ArrowUpIcon, SparklesIcon } from "lucide-react";
import { type ReactNode, useId } from "react";

import type { Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { IconButton } from "@/shared/kit";

import { type ColumnInfo, useColumnsOf } from "../model/context";
import { opKey } from "../model/ops";
import { TYPES } from "../model/words";
import { FieldRow } from "./FieldRow";
import {
  Choice,
  ColumnSelect,
  ColumnsSelect,
  ExpressionInput,
  PortSelect,
  Rows,
  TextInput,
  toMapping,
  valueParse,
  valueShow,
} from "./inputs";
import { textOf } from "@/shared/lib/text";

type Props = {
  op: Value;
  onChange: (op: Value) => void;
  /** The columns before the step. */
  columns: ColumnInfo[];
  /** Diagnostics of the step, with `field` relative to it. */
  errors: Diagnostic[];
  variables: string[];
  /** The inputs of the transform: port to dataset. A join reads one of them. */
  ports: Record<string, string>;
  /** Makes a dataset an input of the transform and returns its port. */
  onWire: (data: string) => string;
  /** What the transform writes, which it cannot read. */
  written: string[];
  disabled?: boolean | undefined;
};

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);
const mapping = (value: unknown): [string, unknown][] => Object.entries((value as Value | null) ?? {});

/** The form of one step. Every change is an edit of its YAML. */
export function OpForm({ op, onChange, columns, errors, variables, ports, onWire, written, disabled }: Props) {
  const key = opKey(op);
  const id = useId();
  const value = op[key];
  const inner = (typeof value === "object" && value !== null && !Array.isArray(value) ? value : {}) as Value;
  const columnsOf = useColumnsOf();
  /** The columns of the dataset behind a port. */
  const behind = (port: unknown) => columnsOf(typeof port === "string" ? ports[port] : undefined);
  const wiring = { ports, onWire, except: written };
  const set = (next: unknown) => onChange({ [key]: next });
  const patch = (changes: Value) => {
    const next = { ...inner, ...changes };
    set(Object.fromEntries(Object.entries(next).filter(([, item]) => item !== undefined)));
  };
  const own = (part: string) => errors.filter((item) => item.field === part || item.field.endsWith(`.${part}`));
  const rest = errors.filter((item) => item.field === key || item.field === "");
  const shared = { disabled };

  const expressions = (
    entries: [string, unknown][],
    save: (entries: [string, unknown][]) => void,
    add: string,
    sample: string,
  ) => (
    <Rows
      entries={entries}
      onChange={save}
      add={add}
      fresh={() => [`column_${entries.length + 1}`, ""]}
      disabled={disabled}
      row={([name, sql], update) => (
        <>
          <TextInput
            value={name}
            onCommit={(next) => update([next, sql])}
            className="w-40 shrink-0"
            aria-label="Column name"
            {...shared}
          />
          <ExpressionInput
            value={textOf(sql)}
            onChange={(next) => update([name, next])}
            columns={columns}
            variables={variables}
            placeholder={sample}
            invalid={own(name).length > 0}
            {...shared}
          />
        </>
      )}
      below={([name]) =>
        own(name).map((item) => (
          <p key={item.message} className="pl-42 text-sm text-destructive-ink" role="alert">
            {item.message}
          </p>
        ))
      }
    />
  );

  const forms: Record<string, () => ReactNode> = {
    filter: () => (
      <FieldRow
        id={id}
        label="Condition"
        hint="A Polars SQL expression, such as amount > 100 AND kind = 'purchase'"
        errors={errors}
      >
        <ExpressionInput
          id={id}
          value={textOf(value)}
          onChange={set}
          columns={columns}
          variables={variables}
          placeholder="amount > 100"
          invalid={errors.length > 0}
          {...shared}
        />
      </FieldRow>
    ),
    with_columns: () =>
      expressions(mapping(value), (entries) => set(toMapping(entries)), "Add column", "COALESCE(amount, 0)"),
    select: () => (
      <FieldRow label="Columns to keep, in order" errors={rest}>
        <ColumnsSelect value={list(value)} onChange={set} columns={columns} {...shared} />
      </FieldRow>
    ),
    drop: () => (
      <FieldRow label="Columns to remove" errors={rest}>
        <ColumnsSelect value={list(value)} onChange={set} columns={columns} {...shared} />
      </FieldRow>
    ),
    explode: () => (
      <FieldRow label="List columns" errors={rest}>
        <ColumnsSelect
          value={list(value)}
          onChange={set}
          columns={columns.filter((column) => column.type.startsWith("List"))}
          {...shared}
        />
      </FieldRow>
    ),
    drop_nulls: () => (
      <FieldRow label="Columns to test" hint="Empty tests every column" errors={rest}>
        <ColumnsSelect value={list(value)} onChange={set} columns={columns} {...shared} />
      </FieldRow>
    ),
    rename: () => (
      <FieldRow label="New names" errors={rest}>
        <Rows
          entries={mapping(value)}
          onChange={(entries) => set(toMapping(entries))}
          add="Rename a column"
          fresh={() => [columns.find((column) => !(column.name in inner))?.name ?? "", ""]}
          disabled={disabled}
          row={([from, to], update) => (
            <>
              <ColumnSelect value={from} onChange={(next) => update([next, to])} columns={columns} {...shared} />
              <TextInput
                value={String(to)}
                onCommit={(next) => update([from, next])}
                placeholder="new name"
                {...shared}
              />
            </>
          )}
        />
      </FieldRow>
    ),
    cast: () => (
      <FieldRow label="New types" errors={rest}>
        <Rows
          entries={mapping(value)}
          onChange={(entries) => set(toMapping(entries))}
          add="Change a type"
          fresh={() => [columns.find((column) => !(column.name in inner))?.name ?? "", "String"]}
          disabled={disabled}
          row={([column, type], update) => (
            <>
              <ColumnSelect value={column} onChange={(next) => update([next, type])} columns={columns} {...shared} />
              <Choice
                value={String(type)}
                options={[...new Set([String(type), ...TYPES])].map((name) => ({
                  value: name,
                  label: name.split("(")[0] ?? name,
                }))}
                onChange={(next) => update([column, next])}
                {...shared}
              />
            </>
          )}
        />
      </FieldRow>
    ),
    sort: () => (
      <FieldRow label="Order by" errors={rest}>
        <Rows
          entries={list(value).map((term) => {
            const [, column = term, down] =
              /^\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(?:FIRST|LAST))?\s*$/i.exec(term) ?? [];
            return [column, down?.toUpperCase() === "DESC"] as [string, boolean];
          })}
          onChange={(entries) => set(entries.map(([column, down]) => (down ? `${column} DESC NULLS LAST` : column)))}
          add="Add a column"
          fresh={() => [columns[0]?.name ?? "", false]}
          disabled={disabled}
          row={([column, down], update) => (
            <>
              <ColumnSelect value={column} onChange={(next) => update([next, down])} columns={columns} {...shared} />
              <Button
                type="button"
                variant="outline"
                className="w-36 shrink-0 font-normal"
                disabled={disabled ?? false}
                onClick={() => update([column, !down])}
              >
                {down ? <ArrowDownIcon /> : <ArrowUpIcon />} {down ? "Descending" : "Ascending"}
              </Button>
            </>
          )}
        />
      </FieldRow>
    ),
    unique: () => (
      <>
        <FieldRow label="Key columns" hint="Empty compares whole rows" errors={rest}>
          <ColumnsSelect value={list(inner.by)} onChange={(by) => patch({ by })} columns={columns} {...shared} />
        </FieldRow>
        <FieldRow label="Row to keep">
          <Choice
            value={textOf(inner.keep, "first")}
            options={["first", "last", "any", "none"]}
            onChange={(keep) => patch({ keep })}
            {...shared}
          />
        </FieldRow>
      </>
    ),
    fill_null: () => (
      <>
        <FieldRow label="Columns" errors={rest}>
          <ColumnsSelect
            value={list(inner.columns)}
            onChange={(next) => patch({ columns: next })}
            columns={columns}
            {...shared}
          />
        </FieldRow>
        <FieldRow label="Fill with">
          <div className="flex gap-2">
            <Choice
              value={inner.strategy ? textOf(inner.strategy) : "value"}
              options={[
                { value: "value", label: "a value" },
                ...["forward", "backward", "min", "max", "mean", "zero", "one"].map((name) => ({
                  value: name,
                  label: name,
                })),
              ]}
              onChange={(next) =>
                patch(next === "value" ? { strategy: undefined, value: 0 } : { strategy: next, value: undefined })
              }
              {...shared}
            />
            {!inner.strategy && (
              <TextInput
                value={valueShow(inner.value)}
                onCommit={(next) => patch({ value: valueParse(next) })}
                {...shared}
              />
            )}
          </div>
        </FieldRow>
      </>
    ),
    limit: () => (
      <FieldRow id={id} label="Rows to keep" errors={rest}>
        <Input
          id={id}
          type="number"
          min={0}
          value={textOf(value)}
          disabled={disabled}
          onChange={(event) => set(Math.max(0, Number(event.target.value)))}
        />
      </FieldRow>
    ),
    group_by: () => (
      <>
        <FieldRow label="Group by" errors={own("by")}>
          <ColumnsSelect value={list(inner.by)} onChange={(by) => patch({ by })} columns={columns} {...shared} />
        </FieldRow>
        <FieldRow
          label="Aggregates"
          hint="Such as SUM(amount) or COUNT(*) FILTER (WHERE kind = 'purchase')"
          errors={rest}
        >
          {expressions(
            mapping(inner.agg),
            (entries) => patch({ agg: toMapping(entries) }),
            "Add aggregate",
            "SUM(amount)",
          )}
        </FieldRow>
      </>
    ),
    join: () => (
      <JoinForm
        inner={inner}
        patch={patch}
        columns={columns}
        other={behind(inner.with)}
        errors={errors}
        wiring={wiring}
        disabled={disabled}
      />
    ),
    join_asof: () => {
      const other = behind(inner.with);
      const both = columns.filter((column) => other.some((item) => item.name === column.name));
      return (
        <>
          <FieldRow id={id} label="Join with" errors={rest}>
            <PortSelect
              id={id}
              value={textOf(inner.with)}
              onChange={(next) => patch({ with: next })}
              {...wiring}
              {...shared}
            />
          </FieldRow>
          <FieldRow label="Time or number to match on">
            <ColumnSelect value={textOf(inner.on)} onChange={(on) => patch({ on })} columns={both} {...shared} />
          </FieldRow>
          <FieldRow label="Within the same">
            <ColumnsSelect
              value={list(inner.by)}
              onChange={(by) => patch({ by: by.length ? by : undefined })}
              columns={both}
              {...shared}
            />
          </FieldRow>
          <FieldRow label="Direction">
            <Choice
              value={textOf(inner.strategy, "backward")}
              options={["backward", "forward", "nearest"]}
              onChange={(strategy) => patch({ strategy })}
              {...shared}
            />
          </FieldRow>
          <FieldRow label="Tolerance" hint="Such as 2d or 1h. Empty has no limit">
            <TextInput
              value={valueShow(inner.tolerance)}
              onCommit={(next) => patch({ tolerance: next ? valueParse(next) : undefined })}
              {...shared}
            />
          </FieldRow>
        </>
      );
    },
    concat: () => (
      <>
        <FieldRow label="Datasets to append" errors={rest}>
          <Rows
            entries={list(inner.with).map((name) => [name, null] as [string, null])}
            onChange={(entries) => patch({ with: entries.map(([name]) => name) })}
            add="Add a dataset"
            fresh={() => ["", null]}
            disabled={disabled}
            row={([name], update) => (
              <PortSelect value={name} onChange={(next) => update([next, null])} {...wiring} {...shared} />
            )}
          />
        </FieldRow>
        <FieldRow
          label="Columns that differ"
          hint="Diagonal keeps all columns and fills with null. Relaxed finds a common type"
        >
          <Choice
            value={textOf(inner.how, "vertical")}
            options={["vertical", "vertical_relaxed", "diagonal", "diagonal_relaxed"]}
            onChange={(how) => patch({ how })}
            {...shared}
          />
        </FieldRow>
      </>
    ),
    unpivot: () => (
      <>
        <FieldRow label="Columns that become rows" errors={rest}>
          <ColumnsSelect value={list(inner.on)} onChange={(on) => patch({ on })} columns={columns} {...shared} />
        </FieldRow>
        <FieldRow label="Columns to keep">
          <ColumnsSelect
            value={list(inner.index)}
            onChange={(index) => patch({ index })}
            columns={columns}
            {...shared}
          />
        </FieldRow>
        <div className="grid grid-cols-2 gap-4">
          <FieldRow label="Name column">
            <TextInput
              value={textOf(inner.variable_name, "variable")}
              onCommit={(next) => patch({ variable_name: next })}
              {...shared}
            />
          </FieldRow>
          <FieldRow label="Value column">
            <TextInput
              value={textOf(inner.value_name, "value")}
              onCommit={(next) => patch({ value_name: next })}
              {...shared}
            />
          </FieldRow>
        </div>
      </>
    ),
    pivot: () => (
      <>
        <FieldRow label="Column whose values become columns" errors={rest}>
          <ColumnSelect value={textOf(inner.on)} onChange={(on) => patch({ on })} columns={columns} {...shared} />
        </FieldRow>
        <FieldRow
          label="Those values"
          hint="They must be listed, because the columns are known before the data is read"
        >
          <TextInput
            value={list(inner.on_columns).join(", ")}
            onCommit={(next) =>
              patch({
                on_columns: next
                  .split(",")
                  .map((item) => valueParse(item.trim()))
                  .filter((item) => item !== ""),
              })
            }
            placeholder="a, b, c"
            {...shared}
          />
        </FieldRow>
        <FieldRow label="One row per">
          <ColumnsSelect
            value={list(inner.index)}
            onChange={(index) => patch({ index })}
            columns={columns}
            {...shared}
          />
        </FieldRow>
        <div className="grid grid-cols-2 gap-4">
          <FieldRow label="Values from">
            <ColumnSelect
              value={textOf(inner.values)}
              onChange={(values) => patch({ values })}
              columns={columns}
              {...shared}
            />
          </FieldRow>
          <FieldRow label="If several">
            <Choice
              value={textOf(inner.aggregate, "first")}
              options={["first", "last", "min", "max", "sum", "mean", "median", "len"]}
              onChange={(aggregate) => patch({ aggregate })}
              {...shared}
            />
          </FieldRow>
        </div>
      </>
    ),
  };
  const form = forms[key];
  return (
    <FieldGroup className="gap-5">
      {form ? form() : <p className="text-sm text-muted-foreground">Edit the step {key} as YAML.</p>}
    </FieldGroup>
  );
}

type JoinProps = {
  inner: Value;
  patch: (changes: Value) => void;
  columns: ColumnInfo[];
  other: ColumnInfo[];
  errors: Diagnostic[];
  wiring: { ports: Record<string, string>; onWire: (data: string) => string; except: string[] };
  disabled?: boolean | undefined;
};

/** Suggests key columns whose names and types match on both sides. */
function JoinForm({ inner, patch, columns, other, errors, wiring, disabled }: JoinProps) {
  const both = columns.filter((column) => other.some((item) => item.name === column.name));
  const matching = both.filter((column) =>
    other.some((item) => item.name === column.name && item.type === column.type),
  );
  const keys = list(inner.on);
  const named = Boolean(inner.left_on);
  const suggested = matching.filter((column) => !keys.includes(column.name));
  const how = textOf(inner.how, "inner");
  const id = useId();
  return (
    <>
      <FieldRow id={id} label="Join with" errors={errors.filter((item) => item.field.endsWith("with"))}>
        <PortSelect
          id={id}
          value={textOf(inner.with)}
          onChange={(next) => patch({ with: next })}
          {...wiring}
          disabled={disabled}
        />
      </FieldRow>
      {how !== "cross" && !named && (
        <FieldRow
          label="Key columns"
          errors={errors.filter((item) => !item.field.endsWith("with"))}
          hint={other.length && !both.length ? "No column has the same name on both sides" : undefined}
        >
          <ColumnsSelect value={keys} onChange={(on) => patch({ on })} columns={both} disabled={disabled} />
          {keys.length === 0 && suggested.length > 0 && !disabled && (
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <SparklesIcon className="size-3.5" /> Same name and type:
              {suggested.slice(0, 4).map((column) => (
                <Button
                  key={column.name}
                  type="button"
                  variant="secondary"
                  size="xs"
                  className="font-mono"
                  onClick={() => patch({ on: [...keys, column.name] })}
                >
                  {column.name}
                </Button>
              ))}
            </div>
          )}
        </FieldRow>
      )}
      {how !== "cross" && (named || (!both.length && other.length > 0)) && (
        <FieldRow label="Keys with different names">
          <div className="grid grid-cols-2 gap-2">
            <ColumnSelect
              value={list(inner.left_on)[0] ?? ""}
              onChange={(next) => patch({ left_on: [next], right_on: inner.right_on ?? [""], on: undefined })}
              columns={columns}
              placeholder="Here"
              disabled={disabled}
            />
            <ColumnSelect
              value={list(inner.right_on)[0] ?? ""}
              onChange={(next) => patch({ right_on: [next], left_on: inner.left_on ?? [""], on: undefined })}
              columns={other}
              placeholder="There"
              disabled={disabled}
            />
          </div>
          {named && !disabled && (
            <IconButton
              label="Use columns with the same name"
              type="button"
              variant="outline"
              onClick={() => patch({ left_on: undefined, right_on: undefined, on: [] })}
            >
              <ArrowUpIcon />
            </IconButton>
          )}
        </FieldRow>
      )}
      <FieldRow id={`${id}-how`} label="Rows to keep">
        <Choice
          id={`${id}-how`}
          value={how}
          options={[
            { value: "left", label: "Left: every row from here" },
            { value: "inner", label: "Inner: rows with a match" },
            { value: "right", label: "Right: every row from there" },
            { value: "full", label: "Full: every row from both" },
            { value: "semi", label: "Semi: rows from here that have a match" },
            { value: "anti", label: "Anti: rows from here without a match" },
            { value: "cross", label: "Cross: every combination" },
          ]}
          onChange={(next) => patch({ how: next, ...(next === "cross" ? { on: undefined } : {}) })}
          disabled={disabled}
        />
      </FieldRow>
    </>
  );
}
