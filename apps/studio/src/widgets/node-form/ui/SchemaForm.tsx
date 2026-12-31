import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { type ReactNode, useId } from "react";

import { SHARED, type Value } from "@/entities/flow";
import type { Diagnostic } from "@/shared/api";
import { Combobox } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Switch } from "@datenstrecke/ui/components/switch";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { type ColumnInfo, isNumber, useColumnsOf } from "../model/context";
import { OPS } from "../model/ops";
import { type Definitions, resolved, type Schema, useFlowSchema } from "../model/schema";
import { useStep } from "../model/step";
import { labelled } from "../model/words";
import { type Chosen, columnsChosen, ColumnsPick } from "./ColumnsPick";
import { ConditionInput } from "./ConditionInput";
import { DateFormats } from "./DateFormats";
import { FieldRow } from "./FieldRow";
import { FieldsInput } from "./FieldsInput";
import { ExpressionInput } from "./ExpressionInput";
import { Choice, ColumnSelect, ColumnsSelect, PortSelect, TextInput, valueParse, valueShow } from "./inputs";
import { OrderInput } from "./OrderInput";
import { ParamsInput } from "./ParamsInput";
import { ValuesInput } from "./ValueInput";

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map((item) => textOf(item)) : []);

/** Better words than the name of the field. The hints are the descriptions in the engine. */
const LABELS: Record<string, string> = {
  into: t`New column`,
  by: t`Within each`,
  with: t`Join with`,
  suffix: t`Suffix`,
  how: t`Rows without a match`,
  within: t`Largest distance`,
  "across.name": t`Names of the results`,
  "compare_rows.keep": t`Keep`,
  "compare_rows.with": t`Compare with`,
  "date_diff.to": t`To`,
  "date_shift.by": t`How far`,
  "distance.from": t`From`,
  "from_list.descending": t`Largest first`,
  "from_list.separator": t`Between the items`,
  "from_list.take": t`Take`,
  "from_list.value": t`The item`,
  "distance.to": t`To`,
  "join_area.area": t`Column with the areas`,
  "join_area.at": t`Place here`,
  "join_fuzzy.by": t`Must be equal`,
  "join_fuzzy.on": t`Text here`,
  "join_fuzzy.to": t`Text there`,
  "join_fuzzy.keep": t`Keep`,
  "join_near.at": t`Place here`,
  "join_near.keep": t`Keep`,
  "join_near.to": t`Place there`,
  "mask.first": t`Readable at the start`,
  "mask.last": t`Readable at the end`,
  "outliers.action": t`What to do with them`,
  "parse_dates.to": t`Read them as`,
  "replace.match": t`Find it`,
  "replace.to": t`Replace by`,
  "split_column.by": t`Split at`,
  "split_column.into": t`New columns`,
  "top.order": t`What comes first`,
  "transpose.columns": t`Those values`,
  "transpose.names": t`Column with the new names`,
  "url_parts.params": t`Parameters`,
};
const OPTIONS: Record<string, string> = {
  all: t`All that match`,
  best: t`The most similar one`,
  clip: t`Set to the bound`,
  datetime: t`Date and time`,
  deviation: t`Standard deviations from the mean`,
  drop: t`Drop the row`,
  inner: t`Leave them out`,
  iqr: t`Distance from the quartiles`,
  km: t`Kilometres`,
  left: t`Keep them`,
  m: t`Metres`,
  mark: t`Mark in a new column`,
  mi: t`Miles`,
  min_max: t`Between 0 and 1`,
  nearest: t`The nearest one`,
  null: t`Make it null`,
  part: t`Anywhere in a value`,
  pattern: t`As a regular expression`,
  robust: t`By median and quartiles`,
  standard: t`Mean 0, deviation 1`,
  whole: t`As the whole value`,
};
/** Options that mean something else in one op than in the others. */
const IN_OP: Record<string, Record<string, string>> = {
  "compare_rows.keep": { both: t`Rows that both have`, only_here: t`Rows that only this one has` },
  "date_diff.unit": { working_day: t`Working day, from Monday to Friday` },
  "date_shift.unit": { working_day: t`Working day, from Monday to Friday` },
  "from_list.take": {
    length: t`How many items there are`,
    text: t`One text with all items`,
    first: t`The first item`,
    last: t`The last item`,
    contains: t`Whether an item is there`,
    sorted: t`The items in order`,
  },
};
const optionLabel = (path: string, option: string) => IN_OP[path]?.[option] ?? OPTIONS[option] ?? labelled(option);

/** Fields that only mean something with one choice in another field. */
const ONLY_WITH: Record<string, { field: string; value: string }> = {
  "from_list.separator": { field: "take", value: "text" },
  "from_list.value": { field: "take", value: "contains" },
  "from_list.descending": { field: "take", value: "sorted" },
};
const isMeant = (path: string, inner: Value) => {
  const needs = ONLY_WITH[path];
  return !needs || inner[needs.field] === needs.value;
};

/** Fields whose description says no more than the label. */
const CLEAR = new Set(["columns", "with", "compare_rows.keep", "join_fuzzy.on", "join_fuzzy.to"]);

/** Fields of which only one is given. They are one choice with its value. */
const ONE_OF: Record<string, { label: string; fields: Record<string, { label: string; start: unknown }> }> = {
  bin: {
    label: t`Bins`,
    fields: {
      edges: { label: t`Between edges that I give`, start: [10, 100] },
      equal: { label: t`Equally wide`, start: 4 },
      quantiles: { label: t`With equally many rows`, start: 4 },
    },
  },
  sample: {
    label: t`Size`,
    fields: {
      rows: { label: t`A number of rows`, start: 1000 },
      fraction: { label: t`A share of the rows`, start: 0.1 },
    },
  },
};

type FieldProps = {
  /** The op and the field, such as `clip.min`. */
  path: string;
  schema: Schema;
  definitions: Definitions;
  value: unknown;
  set: (value: unknown) => void;
  /** All settings of the op, for a control that depends on another one. */
  inner: Value;
  patch: (changes: Value) => void;
  id: string;
  invalid: boolean;
};

const rank = (name: string) => (name === "with" ? 0 : name === "suffix" ? 2 : 1);

/** The definition of one op: the only one that has its key, and beside it nothing but what every op has. */
function opSchema(key: string, definitions: Definitions): Schema | undefined {
  const found = Object.values(definitions).find(
    ({ properties = {} }) =>
      key in properties && Object.keys(properties).every((name) => name === key || SHARED.has(name)),
  );
  return found?.properties?.[key] && resolved(found.properties[key], definitions);
}

/** Numbers or names that are written with commas between them. */
function ListInput({
  value,
  onChange,
  numeric,
  ...common
}: {
  value: unknown;
  onChange: (value: unknown[] | undefined) => void;
  numeric?: boolean;
  id?: string;
  placeholder?: string;
  disabled?: boolean;
  invalid?: boolean;
}) {
  return (
    <TextInput
      {...common}
      value={list(value).join(", ")}
      onCommit={(text) => {
        const items = text
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean);
        const numbers = items.map(Number).filter((item) => !Number.isNaN(item));
        onChange(items.length ? (numeric ? numbers.toSorted((a, b) => a - b) : items) : undefined);
      }}
    />
  );
}

/** Latitude and longitude: two columns, or two numbers where a fixed place is allowed. */
function PlaceInput({
  value,
  onChange,
  columns,
  fixed,
  disabled,
}: {
  value: unknown;
  onChange: (value: unknown[]) => void;
  columns: ColumnInfo[];
  fixed: boolean;
  disabled: boolean;
}) {
  const parts = Array.isArray(value) ? (value as unknown[]) : [];
  return (
    <div className="grid grid-cols-2 gap-2">
      {["Latitude", "Longitude"].map((label, at) => (
        <Combobox
          key={label}
          free
          value={textOf(parts[at])}
          onChange={(next) => {
            const number = fixed && next.trim() !== "" && !Number.isNaN(Number(next));
            onChange([0, 1].map((other) => (other === at ? (number ? Number(next) : next) : (parts[other] ?? ""))));
          }}
          options={columns.map((column) => ({ value: column.name, hint: column.type }))}
          placeholder={fixed ? t`${label}: a column or a number` : label}
          disabled={disabled}
        />
      ))}
    </div>
  );
}

/** Controls that know more than the schema says. */
const SPECIAL: Record<string, (props: FieldProps) => ReactNode> = {
  "parse_dates.formats": ({ value, inner, patch }) => <Formats value={value} inner={inner} patch={patch} />,
  "unpack.fields": ({ value, inner, set }) => (
    <FieldsInput
      column={textOf(inner.column)}
      value={(value ?? {}) as Record<string, string>}
      onChange={(next) => set(Object.keys(next).length ? next : undefined)}
    />
  ),
  "date_shift.by": (props) => <StepsInput {...props} />,
  "url_parts.params": ({ value, inner, set }) => (
    <ParamsInput
      column={textOf(inner.column)}
      value={list(value)}
      onChange={(next) => set(next.length ? next : undefined)}
    />
  ),
  "from_list.value": (props) => <ItemInput {...props} />,
  "transpose.columns": ({ value, inner, set }) => (
    <ValuesInput
      column={textOf(inner.names)}
      value={list(value)}
      onChange={(next) => set(next.length ? next : undefined)}
    />
  ),
};

type InputProps = Pick<FieldProps, "value" | "set" | "id" | "invalid">;

/** One value, which can be a number as well as a text. */
function ItemInput({ value, set, id, invalid }: InputProps) {
  const { disabled } = useStep();
  const common = { id, invalid, disabled };
  return <TextInput value={valueShow(value)} onCommit={(next) => set(valueParse(next))} {...common} />;
}

/** A number of steps, or the column that holds it. */
function StepsInput({ value, set, id, invalid }: InputProps) {
  const { columns, disabled } = useStep();
  return (
    <Combobox
      free
      id={id}
      invalid={invalid}
      value={textOf(value)}
      onChange={(next) => set(/^[+-]?\d+$/.test(next.trim()) ? Number(next) : next)}
      options={columns
        .filter((column) => isNumber(column.type))
        .map((column) => ({ value: column.name, hint: column.type }))}
      placeholder={t`A number or a column`}
      disabled={disabled}
    />
  );
}

function Formats({ value, inner, patch }: Pick<FieldProps, "value" | "inner" | "patch">) {
  const { columns } = useStep();
  const [column = ""] = columnsChosen((inner.columns ?? []) as Chosen, columns);
  return (
    <DateFormats
      column={column}
      value={list(value)}
      onChange={(formats, to) => patch({ formats, ...(to ? { to: to === "date" ? undefined : to } : {}) })}
    />
  );
}

/** The control of one field, chosen by its type and by what its text names. */
function Control(props: FieldProps) {
  const { path, schema: raw, definitions, value, set, inner, id, invalid } = props;
  const { columns, variables, ports, onWire, outputs, disabled } = useStep();
  const columnsOf = useColumnsOf();
  const takes = OPS[path.split(".")[0] ?? ""]?.takes;
  const fitting = takes ? columns.filter((column) => takes(column.type)) : columns;
  const offered = fitting.length ? fitting : columns;
  const common = { id, disabled, invalid };
  const special = SPECIAL[path];
  if (special) return special(props);
  if (raw.$ref?.endsWith("/Chosen"))
    return <ColumnsPick value={value} onChange={set} columns={offered} all={columns} disabled={disabled} />;
  const schema = resolved(raw, definitions);
  const items = schema.items && resolved(schema.items, definitions);
  if (schema.enum)
    return (
      <Choice
        value={textOf(value ?? schema.default)}
        options={schema.enum.map((option) => ({ value: option, label: optionLabel(path, option) }))}
        onChange={set}
        {...common}
      />
    );
  if (schema.type === "boolean")
    return <Switch id={id} checked={Boolean(value ?? schema.default)} onCheckedChange={set} disabled={disabled} />;
  if (schema.type === "integer" || schema.type === "number")
    return (
      <TextInput
        type="number"
        value={valueShow(value ?? schema.default)}
        onCommit={(next) => set(next === "" ? undefined : Number(next))}
        {...common}
      />
    );
  if (items) {
    const mixed = items.anyOf?.map((item) => item.format ?? item.type) ?? [];
    if (schema.maxItems === 2) {
      const there = items.format === "other_column" ? columnsOf(ports[textOf(inner.with)]) : offered;
      return (
        <PlaceInput value={value} onChange={set} columns={there} fixed={mixed.includes("number")} disabled={disabled} />
      );
    }
    if (items.enum)
      return (
        <ToggleGroup
          type="multiple"
          variant="outline"
          size="sm"
          className="flex-wrap"
          spacing={1}
          value={list(value)}
          // In the order of the menu, whatever the order of the clicks.
          onValueChange={(next: string[]) => set(items.enum?.filter((option) => next.includes(option)))}
          disabled={disabled}
        >
          {items.enum.map((option) => (
            <ToggleGroupItem key={option} value={option}>
              {labelled(option)}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      );
    if (items.format === "order")
      return <OrderInput value={list(value)} onChange={set} columns={columns} disabled={disabled} />;
    if (items.format === "column")
      return (
        <ColumnsSelect
          value={list(value)}
          onChange={(next) => set(next.length ? next : undefined)}
          columns={columns}
          disabled={disabled}
        />
      );
    return (
      <ListInput
        value={value}
        onChange={set}
        numeric={items.type === "number"}
        placeholder={items.type === "number" ? "10, 100" : t`first, second`}
        {...common}
      />
    );
  }
  switch (schema.format) {
    case "column":
      return <ColumnSelect value={textOf(value)} onChange={set} columns={offered} {...common} />;
    case "other_column":
      return (
        <ColumnSelect value={textOf(value)} onChange={set} columns={columnsOf(ports[textOf(inner.with)])} {...common} />
      );
    case "input":
      return (
        <PortSelect
          value={textOf(value)}
          onChange={set}
          ports={ports}
          onWire={onWire}
          except={Object.values(outputs)}
          {...common}
        />
      );
    case "new_column":
      // Without a name of its own, the result takes the place of the column.
      return (
        <TextInput
          value={textOf(value ?? schema.default)}
          onCommit={(next) => set(next === "" ? (schema.default ?? undefined) : next)}
          {...common}
        />
      );
    case "condition":
      return <ConditionInput value={textOf(value)} onChange={set} id={id} invalid={invalid} />;
    case "expression":
      return (
        <ExpressionInput value={textOf(value)} onChange={set} columns={columns} variables={variables} {...common} />
      );
    default:
      return <TextInput value={valueShow(value ?? schema.default ?? "")} onCommit={(next) => set(next)} {...common} />;
  }
}

type Props = {
  op: string;
  inner: Value;
  patch: (changes: Value) => void;
  errors: Diagnostic[];
};

/** The form of an op as the engine describes it, so that a new op needs none of its own. */
export function SchemaForm({ op, inner, patch, errors }: Props) {
  const { data: root } = useFlowSchema();
  const { single, disabled } = useStep();
  const base = useId();
  if (!root) return <Skeleton className="h-40" />;
  const definitions = root.$defs ?? {};
  const schema = opSchema(op, definitions);
  if (!schema?.properties)
    return (
      <p className="text-sm text-muted-foreground">
        <Trans>Edit the step {op} as YAML.</Trans>
      </p>
    );
  const required = new Set(schema.required ?? []);
  const choice = ONE_OF[op];
  const chosen = choice && Object.keys(choice.fields).find((name) => inner[name] !== undefined && inner[name] !== null);
  const fields = Object.entries(schema.properties)
    .filter(([name]) => (!choice || !(name in choice.fields)) && !(single && name === "with"))
    .filter(([name]) => isMeant(`${op}.${name}`, inner))
    // First what is joined, and last the suffix, which few people need.
    .toSorted(([one], [other]) => rank(one) - rank(other));
  const own = (name: string) =>
    errors.filter((item) => item.field === `${op}.${name}` || item.field.startsWith(`${op}.${name}.`));
  const placed = new Set([...fields.map(([name]) => name), chosen ?? ""].flatMap(own));
  const rest = errors.filter((item) => !placed.has(item));

  const control = (name: string, raw: Schema) => {
    const { default: usual } = resolved(raw, definitions);
    /** What is as usual is not written down. */
    const set = (value: unknown) => {
      const next = !required.has(name) && JSON.stringify(value) === JSON.stringify(usual) ? undefined : value;
      const lost = Object.keys(inner).filter((other) => !isMeant(`${op}.${other}`, { ...inner, [name]: next }));
      patch({ ...Object.fromEntries(lost.map((other) => [other, undefined])), [name]: next });
    };
    return (
      <Control
        path={`${op}.${name}`}
        schema={raw}
        definitions={definitions}
        value={inner[name]}
        set={set}
        inner={inner}
        patch={patch}
        id={`${base}-${name}`}
        invalid={own(name).length > 0}
      />
    );
  };
  return (
    <>
      {rest.map((item) => (
        <p key={item.message} className="text-sm text-destructive-ink" role="alert">
          {item.message}
        </p>
      ))}
      {fields.map(([name, raw], index) => {
        const known = resolved(raw, definitions);
        const inline = known.type === "boolean";
        return (
          <div key={name} className="contents">
            <FieldRow
              id={`${base}-${name}`}
              label={LABELS[`${op}.${name}`] ?? LABELS[name] ?? labelled(name)}
              hint={CLEAR.has(name) || CLEAR.has(`${op}.${name}`) ? undefined : (raw.description ?? known.description)}
              errors={own(name)}
            >
              <div className={cn(!inline && "w-full")}>{control(name, raw)}</div>
            </FieldRow>
            {/* The choice stands after the column that it is about, or first when there is none. */}
            {choice && index === 0 && (
              <FieldRow label={choice.label} errors={chosen ? own(chosen) : []}>
                <div className="flex flex-wrap items-start gap-2">
                  <Choice
                    className="w-64"
                    value={chosen ?? ""}
                    options={Object.entries(choice.fields).map(([value, { label }]) => ({ value, label }))}
                    onChange={(next) =>
                      patch({
                        ...Object.fromEntries(Object.keys(choice.fields).map((other) => [other, undefined])),
                        [next]: choice.fields[next]?.start,
                        // There is one label for each bin, and now there are others.
                        ...(op === "bin" ? { labels: undefined } : {}),
                      })
                    }
                    disabled={disabled}
                  />
                  {chosen && schema.properties?.[chosen] && (
                    <div className="min-w-32 flex-1">{control(chosen, schema.properties[chosen])}</div>
                  )}
                </div>
              </FieldRow>
            )}
          </div>
        );
      })}
    </>
  );
}
