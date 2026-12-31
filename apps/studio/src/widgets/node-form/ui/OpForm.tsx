import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ArrowUpIcon, SparklesIcon } from "lucide-react";
import { type ReactNode, useId } from "react";

import { opKey, type Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { IconButton } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { type ColumnInfo, useColumnsOf } from "../model/context";
import { type Step, StepProvider, useStep } from "../model/step";
import { useColumnValues } from "../model/values";
import { TYPES } from "../model/words";
import { CaseForm } from "./CaseForm";
import { ColumnsPick } from "./ColumnsPick";
import { ConditionInput } from "./ConditionInput";
import { ExpressionInput } from "./ExpressionInput";
import { ExtractForm } from "./ExtractForm";
import { FieldRow } from "./FieldRow";
import {
  Choice,
  ColumnSelect,
  ColumnsSelect,
  PortSelect,
  Rows,
  TextInput,
  toMapping,
  valueParse,
  valueShow,
} from "./inputs";
import { JoinConditions } from "./JoinConditions";
import { MapForm } from "./MapForm";
import { OrderInput } from "./OrderInput";
import { OutputSwitch } from "./OutputSwitch";
import { ResampleForm } from "./ResampleForm";
import { SchemaForm } from "./SchemaForm";
import { ValuesInput } from "./ValueInput";
import { WindowForm } from "./WindowForm";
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
  /** The outputs of the transform: port to dataset. What it writes, it cannot read. */
  outputs: Record<string, string>;
  /** Where values of a column are looked up. */
  sample: Step["sample"];
  /** Whether it is a transform of its own. */
  single?: boolean;
  disabled?: boolean | undefined;
};

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);
/** Where the value for a null comes from. The first ones take it from other rows, which can be the ones of a group. */
const FILLS = [
  { value: "forward", label: t`the value before` },
  { value: "backward", label: t`the value after` },
  { value: "mean", label: t`the mean` },
  { value: "median", label: t`the median` },
  { value: "mode", label: t`the most frequent value` },
  { value: "min", label: t`the smallest value` },
  { value: "max", label: t`the largest value` },
  { value: "zero", label: "0" },
  { value: "one", label: "1" },
];
const ALONE = new Set(["", "zero", "one"]);
const mapping = (value: unknown): [string, unknown][] => Object.entries((value as Value | null) ?? {});

/** The form of one step. Every change is an edit of its YAML. */
export function OpForm({ op, onChange, errors, ...place }: Props) {
  const { columns, variables, ports, onWire, outputs, sample, single = false, disabled = false } = place;
  return (
    <StepProvider value={{ columns, variables, ports, onWire, outputs, sample, single, disabled }}>
      <OpFields op={op} onChange={onChange} errors={errors} />
    </StepProvider>
  );
}

function OpFields({ op, onChange, errors }: Pick<Props, "op" | "onChange" | "errors">) {
  const { columns, variables, ports, onWire, outputs, single, disabled } = useStep();
  const key = opKey(op);
  const id = useId();
  const value = op[key];
  const inner = (typeof value === "object" && value !== null && !Array.isArray(value) ? value : {}) as Value;
  const columnsOf = useColumnsOf();
  /** The columns of the dataset behind a port. */
  const behind = (port: unknown) => columnsOf(typeof port === "string" ? ports[port] : undefined);
  const wiring = { ports, onWire, except: Object.values(outputs) };
  const set = (next: unknown) => onChange({ ...op, [key]: next });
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
            aria-label={t`Column name`}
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
      <>
        <FieldRow label={t`Keep the rows`} errors={errors}>
          <ConditionInput
            value={textOf(inner.where ?? value)}
            onChange={(where) => set(inner.rest ? { where, rest: inner.rest } : where)}
            invalid={errors.length > 0}
          />
        </FieldRow>
        <OutputSwitch
          label={t`Send the other rows to a dataset of their own`}
          start="rest"
          port={textOf(inner.rest)}
          onChange={(rest) => set(rest ? { where: inner.where ?? value, rest } : inner.where)}
        />
      </>
    ),
    case: () => <CaseForm inner={inner} patch={patch} errors={errors} />,
    map_values: () => <MapForm inner={inner} patch={patch} errors={errors} />,
    window: () => <WindowForm inner={inner} patch={patch} errors={errors} />,
    resample: () => <ResampleForm inner={inner} patch={patch} errors={errors} />,
    extract: () => <ExtractForm inner={inner} patch={patch} errors={errors} />,
    with_columns: () =>
      expressions(mapping(value), (entries) => set(toMapping(entries)), t`Add column`, "COALESCE(amount, 0)"),
    select: () => (
      <FieldRow label={t`Columns to keep, in order`} errors={rest}>
        <ColumnsPick value={value} onChange={set} columns={columns} all={columns} {...shared} />
      </FieldRow>
    ),
    drop: () => (
      <FieldRow label={t`Columns to remove`} errors={rest}>
        <ColumnsPick value={value} onChange={set} columns={columns} all={columns} {...shared} />
      </FieldRow>
    ),
    explode: () => (
      <FieldRow label={t`List columns`} errors={rest}>
        <ColumnsSelect
          value={list(value)}
          onChange={set}
          columns={columns.filter((column) => column.type.startsWith("List"))}
          {...shared}
        />
      </FieldRow>
    ),
    drop_nulls: () => (
      <FieldRow label={t`Columns to test`} hint={t`Empty tests every column`} errors={rest}>
        <ColumnsPick value={value} onChange={set} columns={columns} all={columns} {...shared} />
      </FieldRow>
    ),
    rename: () => (
      <FieldRow label={t`New names`} errors={rest}>
        <Rows
          entries={mapping(value)}
          onChange={(entries) => set(toMapping(entries))}
          add={t`Rename a column`}
          fresh={() => [columns.find((column) => !(column.name in inner))?.name ?? "", ""]}
          disabled={disabled}
          row={([from, to], update) => (
            <>
              <ColumnSelect value={from} onChange={(next) => update([next, to])} columns={columns} {...shared} />
              <TextInput
                value={String(to)}
                onCommit={(next) => update([from, next])}
                placeholder={t`new name`}
                {...shared}
              />
            </>
          )}
        />
      </FieldRow>
    ),
    cast: () => (
      <FieldRow label={t`New types`} errors={rest}>
        <Rows
          entries={mapping(value)}
          onChange={(entries) => set(toMapping(entries))}
          add={t`Change a type`}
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
      <FieldRow label={t`Order by`} errors={rest}>
        <OrderInput value={list(value)} onChange={set} columns={columns} {...shared} />
      </FieldRow>
    ),
    unique: () => (
      <>
        <FieldRow label={t`Key columns`} hint={t`Empty compares whole rows`} errors={rest}>
          <ColumnsSelect value={list(inner.by)} onChange={(by) => patch({ by })} columns={columns} {...shared} />
        </FieldRow>
        <FieldRow label={t`Row to keep`}>
          <Choice
            value={textOf(inner.keep, "first")}
            options={["first", "last", "any", "none"]}
            onChange={(keep) => patch({ keep })}
            {...shared}
          />
        </FieldRow>
        <FieldRow
          id={id}
          label={t`Count the rows`}
          hint={t`A new column with the number of rows that had the same key. Empty adds none`}
        >
          <TextInput
            id={id}
            value={textOf(inner.count)}
            onCommit={(count) => patch({ count: count || undefined })}
            placeholder="copies"
            {...shared}
          />
        </FieldRow>
      </>
    ),
    fill_null: () => (
      <>
        <FieldRow label={t`Columns`} errors={rest}>
          <ColumnsPick
            value={inner.columns}
            onChange={(next) => patch({ columns: next })}
            columns={columns}
            all={columns}
            {...shared}
          />
        </FieldRow>
        <FieldRow label={t`Fill with`}>
          <div className="flex gap-2">
            <Choice
              value={inner.strategy ? textOf(inner.strategy) : "value"}
              options={[{ value: "value", label: t`a value` }, ...FILLS]}
              onChange={(next) =>
                patch({
                  ...(next === "value" ? { strategy: undefined, value: 0 } : { strategy: next, value: undefined }),
                  ...(next === "value" || ALONE.has(next) ? { by: undefined } : {}),
                })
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
        {!ALONE.has(textOf(inner.strategy)) && (
          <FieldRow
            label={t`Within each`}
            hint={t`The value comes from rows of the same group. Empty looks at all rows`}
          >
            <ColumnsSelect
              value={list(inner.by)}
              onChange={(by) => patch({ by: by.length ? by : undefined })}
              columns={columns}
              {...shared}
            />
          </FieldRow>
        )}
      </>
    ),
    limit: () => (
      <FieldRow id={id} label={t`Rows to keep`} errors={rest}>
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
        <FieldRow label={t`Group by`} errors={own("by")}>
          <ColumnsSelect value={list(inner.by)} onChange={(by) => patch({ by })} columns={columns} {...shared} />
        </FieldRow>
        <FieldRow
          label={t`Aggregates`}
          hint={t`Such as SUM(amount) or COUNT(*) FILTER (WHERE kind = 'purchase')`}
          errors={rest}
        >
          {expressions(
            mapping(inner.agg),
            (entries) => patch({ agg: toMapping(entries) }),
            t`Add aggregate`,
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
          {!single && (
            <FieldRow id={id} label={t`Join with`} errors={rest}>
              <PortSelect
                id={id}
                value={textOf(inner.with)}
                onChange={(next) => patch({ with: next })}
                {...wiring}
                {...shared}
              />
            </FieldRow>
          )}
          {single && <Mistakes errors={rest} />}
          <FieldRow label={t`Time or number to match on`}>
            <ColumnSelect value={textOf(inner.on)} onChange={(on) => patch({ on })} columns={both} {...shared} />
          </FieldRow>
          <FieldRow label={t`Within the same`}>
            <ColumnsSelect
              value={list(inner.by)}
              onChange={(by) => patch({ by: by.length ? by : undefined })}
              columns={both}
              {...shared}
            />
          </FieldRow>
          <FieldRow label={t`Direction`}>
            <Choice
              value={textOf(inner.strategy, "backward")}
              options={["backward", "forward", "nearest"]}
              onChange={(strategy) => patch({ strategy })}
              {...shared}
            />
          </FieldRow>
          <FieldRow label={t`Tolerance`} hint={t`Such as 2d or 1h. Empty has no limit`}>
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
        {!single && (
          <FieldRow label={t`Datasets to append`} errors={rest}>
            <Rows
              entries={list(inner.with).map((name) => [name, null] as [string, null])}
              onChange={(entries) => patch({ with: entries.map(([name]) => name) })}
              add={t`Add a dataset`}
              fresh={() => ["", null]}
              disabled={disabled}
              row={([name], update) => (
                <PortSelect value={name} onChange={(next) => update([next, null])} {...wiring} {...shared} />
              )}
            />
          </FieldRow>
        )}
        {single && <Mistakes errors={rest} />}
        <FieldRow
          label={t`Columns that differ`}
          hint={t`Diagonal keeps all columns and fills with null. Relaxed finds a common type`}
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
        <FieldRow label={t`Columns that become rows`} errors={rest}>
          <ColumnsPick value={inner.on} onChange={(on) => patch({ on })} columns={columns} all={columns} {...shared} />
        </FieldRow>
        <FieldRow label={t`Columns to keep`}>
          <ColumnsSelect
            value={list(inner.index)}
            onChange={(index) => patch({ index })}
            columns={columns}
            {...shared}
          />
        </FieldRow>
        <div className="grid grid-cols-2 gap-4">
          <FieldRow label={t`Name column`}>
            <TextInput
              value={textOf(inner.variable_name, "variable")}
              onCommit={(next) => patch({ variable_name: next })}
              {...shared}
            />
          </FieldRow>
          <FieldRow label={t`Value column`}>
            <TextInput
              value={textOf(inner.value_name, "value")}
              onCommit={(next) => patch({ value_name: next })}
              {...shared}
            />
          </FieldRow>
        </div>
      </>
    ),
    pivot: () => <PivotForm inner={inner} patch={patch} errors={rest} />,
  };
  const form = forms[key];
  return (
    <FieldGroup className="gap-5">
      {form ? form() : <SchemaForm op={key} inner={inner} patch={patch} errors={errors} />}
    </FieldGroup>
  );
}

/** Errors that belong to no control of the form. */
const Mistakes = ({ errors }: { errors: Diagnostic[] }) =>
  errors.map((item) => (
    <p key={item.message} className="text-sm text-destructive-ink" role="alert">
      {item.message}
    </p>
  ));

type JoinProps = {
  inner: Value;
  patch: (changes: Value) => void;
  columns: ColumnInfo[];
  other: ColumnInfo[];
  errors: Diagnostic[];
  wiring: { ports: Record<string, string>; onWire: (data: string) => string; except: string[] };
  disabled?: boolean | undefined;
};

/** The kinds of join that know more conditions than equal keys. */
const MATCHED = new Set(["inner", "left", "semi", "anti"]);

/** Suggests key columns whose names and types match on both sides. */
function JoinForm({ inner, patch, columns, other, errors, wiring, disabled }: JoinProps) {
  const { single } = useStep();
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
      {!single && (
        <FieldRow id={id} label={t`Join with`} errors={errors.filter((item) => item.field.endsWith("with"))}>
          <PortSelect
            id={id}
            value={textOf(inner.with)}
            onChange={(next) => patch({ with: next })}
            {...wiring}
            disabled={disabled}
          />
        </FieldRow>
      )}
      {how !== "cross" && !named && (
        <FieldRow
          label={t`Key columns`}
          errors={errors.filter((item) => !item.field.endsWith("with"))}
          hint={other.length && !both.length ? t`No column has the same name on both sides` : undefined}
        >
          <ColumnsSelect value={keys} onChange={(on) => patch({ on })} columns={both} disabled={disabled} />
          {keys.length === 0 && suggested.length > 0 && !disabled && (
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <SparklesIcon className="size-3.5" /> <Trans>Same name and type:</Trans>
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
        <FieldRow label={t`Keys with different names`}>
          <div className="grid grid-cols-2 gap-2">
            <ColumnSelect
              value={list(inner.left_on)[0] ?? ""}
              onChange={(next) => patch({ left_on: [next], right_on: inner.right_on ?? [""], on: undefined })}
              columns={columns}
              placeholder={t`Here`}
              disabled={disabled}
            />
            <ColumnSelect
              value={list(inner.right_on)[0] ?? ""}
              onChange={(next) => patch({ right_on: [next], left_on: inner.left_on ?? [""], on: undefined })}
              columns={other}
              placeholder={t`There`}
              disabled={disabled}
            />
          </div>
          {named && !disabled && (
            <IconButton
              label={t`Use columns with the same name`}
              type="button"
              variant="outline"
              onClick={() => patch({ left_on: undefined, right_on: undefined, on: [] })}
            >
              <ArrowUpIcon />
            </IconButton>
          )}
        </FieldRow>
      )}
      {(MATCHED.has(how) || Array.isArray(inner.where)) && (
        <FieldRow
          label={t`More conditions`}
          hint={t`What must be true besides equal keys, such as a time within a period`}
        >
          <div className="@container">
            <JoinConditions
              value={inner.where}
              onChange={(where) => patch({ where: where.length ? where : undefined })}
              columns={columns}
              other={other}
              disabled={disabled}
            />
          </div>
        </FieldRow>
      )}
      <FieldRow id={`${id}-how`} label={t`Rows to keep`}>
        <Choice
          id={`${id}-how`}
          value={how}
          options={[
            { value: "left", label: t`Left: every row from here` },
            { value: "inner", label: t`Inner: rows with a match` },
            { value: "right", label: t`Right: every row from there` },
            { value: "full", label: t`Full: every row from both` },
            { value: "semi", label: t`Semi: rows from here that have a match` },
            { value: "anti", label: t`Anti: rows from here without a match` },
            { value: "cross", label: t`Cross: every combination` },
          ]}
          onChange={(next) =>
            patch({
              how: next,
              ...(next === "cross"
                ? { on: undefined, where: undefined, unmatched: undefined, unmatched_with: undefined }
                : {}),
            })
          }
          disabled={disabled}
        />
      </FieldRow>
      {how !== "cross" && (
        <FieldRow label={t`Rows without a match`}>
          <OutputSwitch
            label={t`Send the ones from here to a dataset of their own`}
            start="unmatched"
            port={textOf(inner.unmatched)}
            onChange={(unmatched) => patch({ unmatched })}
          />
          <OutputSwitch
            label={t`Send the ones from there to a dataset of their own`}
            start="unmatched_with"
            port={textOf(inner.unmatched_with)}
            onChange={(unmatched_with) => patch({ unmatched_with })}
          />
        </FieldRow>
      )}
    </>
  );
}

const AGGREGATES = ["first", "last", "min", "max", "sum", "mean", "median", "len"];

/** The values of a column become columns. They can be listed, or found in the data with every build. */
function PivotForm({ inner, patch, errors }: Pick<JoinProps, "inner" | "patch" | "errors">) {
  const { columns, disabled } = useStep();
  const on = textOf(inner.on);
  const wanted = list(inner.on_columns);
  const { values } = useColumnValues(on);
  const aggregates = Array.isArray(inner.aggregate) ? inner.aggregate.map(String) : [textOf(inner.aggregate, "first")];
  const sources = Array.isArray(inner.values) ? inner.values.map(String) : [textOf(inner.values)].filter(Boolean);
  /** One is written as itself, and only several as a list. Several name the new columns in another way. */
  const alone = (items: string[], none: string) => (items.length > 1 ? items : (items[0] ?? none));
  return (
    <>
      <FieldRow label={t`Column whose values become columns`} errors={errors}>
        <ColumnSelect
          value={on}
          onChange={(next) => patch({ on: next, on_columns: undefined })}
          columns={columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow
        label={t`Those values`}
        hint={
          wanted.length
            ? t`Only these become columns, also when others appear later`
            : t`Empty finds them in the data with every build. The columns are then known only after a build`
        }
      >
        <ValuesInput
          column={on}
          value={wanted}
          onChange={(next) => patch({ on_columns: next.length ? next.map(valueParse) : undefined })}
          disabled={disabled}
        />
        {!disabled && wanted.length === 0 && values.length > 0 && (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="w-fit"
            onClick={() => patch({ on_columns: values.map((item) => valueParse(item.value)) })}
          >
            <SparklesIcon /> <Trans>List the {values.length} values that are there now</Trans>
          </Button>
        )}
      </FieldRow>
      <FieldRow label={t`One row per`}>
        <ColumnsSelect
          value={list(inner.index)}
          onChange={(index) => patch({ index })}
          columns={columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label={t`Values from`}>
        <ColumnsSelect
          value={sources}
          onChange={(next) => patch({ values: alone(next, "") })}
          columns={columns}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow label={t`If several`} hint={t`More than one gives a set of columns for each`}>
        <ToggleGroup
          type="multiple"
          variant="outline"
          size="sm"
          className="flex-wrap"
          spacing={1}
          value={aggregates}
          onValueChange={(next: string[]) =>
            next.length &&
            patch({
              aggregate: alone(
                AGGREGATES.filter((name) => next.includes(name)),
                "first",
              ),
            })
          }
          disabled={disabled}
        >
          {AGGREGATES.map((name) => (
            <ToggleGroupItem key={name} value={name}>
              {name === "len" ? "count" : name}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </FieldRow>
    </>
  );
}
