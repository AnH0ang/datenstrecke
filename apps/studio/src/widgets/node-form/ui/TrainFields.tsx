/** The controls of the transforms that fit a model. */
import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { cn } from "cn";
import { CheckIcon, PlusIcon, Trash2Icon } from "lucide-react";
import type { ReactNode } from "react";

import type { Value } from "@/entities/flow";
import { Combobox, IconButton } from "@/shared/kit";
import { textOf } from "@/shared/lib/text";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Label } from "@datenstrecke/ui/components/label";
import { RadioGroup, RadioGroupItem } from "@datenstrecke/ui/components/radio-group";
import { Switch } from "@datenstrecke/ui/components/switch";
import { Toggle } from "@datenstrecke/ui/components/toggle";

import { isNumber, isTime } from "../model/context";
import { COMPARING, type FieldProps, useMeasures, useSteps } from "../model/field";
import { nodeSchema, optionsOf, type SchemaOption, useFlowSchema } from "../model/schema";
import { ClustersField, NamesField } from "./ClusterFields";
import { FeaturesTable } from "./FeaturesTable";
import {
  BlendField,
  HolidaysField,
  NumberField,
  NumbersField,
  RangeField,
  RoleField,
  TimeField,
} from "./ForecastFields";
import { Choice, ColumnSelect, ColumnsSelect, Rows, TextInput, toMapping, valueParse, valueShow } from "./inputs";

const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** The options of a field of this transform. */
function useOptions(type: string, field: string) {
  const { data } = useFlowSchema();
  return optionsOf(nodeSchema(type, data?.$defs ?? {})?.properties?.[field]);
}

/** What the transform learns, as far as its settings say it. */
export function useTask(node: FieldProps["node"]): string | undefined {
  const estimators = useOptions("train", "estimator");
  if (node.type === "train") return estimators.find((item) => item.value === node.value.estimator)?.task;
  if (node.type === "train_forecast") return "regression";
  return textOf(node.value.task, "classification");
}

function EstimatorField({ value, set, schema, disabled, invalid, id }: FieldProps) {
  return (
    <Combobox
      free
      mono={false}
      id={id}
      value={textOf(value)}
      onChange={set}
      options={optionsOf(schema)}
      disabled={disabled}
      invalid={invalid}
    />
  );
}

/** A few choices that each need a sentence. `more` is what else there is to say about one. */
function Cards({
  value,
  set,
  schema,
  disabled,
  id,
  more,
}: FieldProps & { more?: (option: SchemaOption) => string | undefined }) {
  const chosen = textOf(value ?? schema.default);
  return (
    <RadioGroup value={chosen} onValueChange={set} disabled={disabled ?? false} className="gap-2" id={id}>
      {optionsOf(schema).map((option) => (
        <Label
          key={option.value}
          htmlFor={`${id}-${option.value}`}
          className={cn(
            "flex cursor-pointer items-start gap-3 rounded-lg border p-3 font-normal",
            option.value === chosen ? "on-main shadow-sm" : "bg-secondary-background hover:bg-accent",
            disabled && "cursor-default",
          )}
        >
          <RadioGroupItem id={`${id}-${option.value}`} value={option.value} className="mt-0.5" />
          <span className="min-w-0 space-y-1.5">
            <span className="block text-sm font-bold">{option.label}</span>
            <span className="block text-xs leading-snug text-muted-foreground">{option.hint}</span>
            {more && <span className="block text-xs leading-snug text-muted-foreground">{more(option)}</span>}
          </span>
        </Label>
      ))}
    </RadioGroup>
  );
}

function PresetField(props: FieldProps) {
  const labels = useAlgorithms(props.node);
  return <Cards {...props} more={(preset) => preset.algorithms?.map((name) => labels[name] ?? name).join(", ")} />;
}

/** The algorithms for the task of the transform, by name. */
function useAlgorithms(node: FieldProps["node"]): Record<string, string> {
  const options = useOptions(node.type, "algorithms");
  const task = textOf(node.value.task, "classification");
  // What forecasts has one task, so nothing says which one.
  const fitting = options.filter((item) => item.task === undefined || item.task === task);
  return Object.fromEntries(fitting.map((item) => [item.value, item.label]));
}

/** Without a choice, the ones of the preset are on. The first click makes them a choice. */
function AlgorithmsField({ node, value, set, disabled }: FieldProps) {
  const labels = useAlgorithms(node);
  const presets = useOptions(node.type, "preset");
  const usual = presets.find((item) => item.value === textOf(node.value.preset, "quick"))?.algorithms ?? [];
  const own = list(value);
  const on = own.length ? own : usual;
  const toggle = (name: string) => {
    const next = Object.keys(labels).filter((item) => (item === name ? !on.includes(name) : on.includes(item)));
    const same = next.length === usual.length && next.every((item) => usual.includes(item));
    if (next.length) set(same ? undefined : next);
  };
  return (
    <div className="flex flex-wrap gap-1.5">
      {Object.entries(labels).map(([name, label]) => (
        <Toggle
          key={name}
          size="sm"
          variant="outline"
          pressed={on.includes(name)}
          onPressedChange={() => toggle(name)}
          disabled={disabled ?? false}
          className={cn("h-7 gap-1 px-2 text-xs font-medium", on.includes(name) && "on-main hover:bg-main")}
        >
          {on.includes(name) && <CheckIcon className="size-3" />}
          {label}
        </Toggle>
      ))}
    </div>
  );
}

function MetricField({ value, set, schema, disabled, invalid, id }: FieldProps) {
  const measures = useMeasures();
  const usual = (schema.options ?? []).filter((item) => typeof item === "string");
  return (
    <Combobox
      free
      id={id}
      value={textOf(value)}
      onChange={(next) => set(next || undefined)}
      options={[
        ...usual.map((name) => ({ value: name })),
        ...measures.map((item) => ({ value: item.function, hint: item.description || t`of the project` })),
      ]}
      placeholder={t`The usual one for the task`}
      disabled={disabled}
      invalid={invalid}
    />
  );
}

/** The functions that an evaluate transform adds to the usual metrics. */
function MetricsField({ value, set, disabled, id }: FieldProps) {
  const measures = useMeasures();
  return (
    <ColumnsSelect
      id={id}
      value={list(value)}
      onChange={(next) => set(next.length ? next : undefined)}
      columns={measures.map((item) => ({ name: item.function, type: "" }))}
      placeholder={t`Add a function`}
      noun="function"
      disabled={disabled}
    />
  );
}

/** How a model is measured: on rows that are held out, in folds, or on the dataset of the input `validation`. */
function ValidationField({ node, value, set, columns, disabled }: FieldProps) {
  const wired = node.inputs.some((slot) => slot.port === "validation" && slot.data);
  if (wired)
    return (
      <p className="text-sm text-muted-foreground">
        <Trans>On the dataset of the input validation. Remove that input to measure another way.</Trans>
      </p>
    );
  const inner = (value ?? { holdout: 0.2 }) as Value;
  const kind = inner.folds === undefined ? "holdout" : "folds";
  const way = Object.fromEntries(Object.entries(inner).filter(([key]) => key === "order" || key === "by"));
  const divided = way.order !== undefined ? "order" : way.by !== undefined ? "by" : "random";
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Choice
          value={kind}
          options={[
            { value: "holdout", label: t`Hold out a share` },
            { value: "folds", label: t`Cross-validate in folds` },
          ]}
          onChange={(next) => set({ [next]: next === "folds" ? 5 : 0.2, ...way })}
          disabled={disabled}
        />
        <TextInput
          type="number"
          value={valueShow(inner[kind])}
          onCommit={(next) => set({ ...inner, [kind]: Number(next) })}
          aria-label={kind === "folds" ? t`Number of folds` : t`Share of the rows`}
          className="w-24 shrink-0"
          disabled={disabled}
        />
      </div>
      <Choice
        value={divided}
        options={[
          { value: "random", label: t`Divide the rows at random` },
          { value: "order", label: t`By time: learn from the past, measure later rows` },
          { value: "by", label: t`By key: rows of one key stay together` },
        ]}
        onChange={(next) =>
          set({
            [kind]: inner[kind],
            ...(next === "order"
              ? { order: columns.find((column) => isTime(column.type))?.name ?? "" }
              : next === "by"
                ? { by: [] }
                : {}),
          })
        }
        disabled={disabled}
      />
      {divided === "order" && (
        <ColumnSelect
          value={textOf(way.order)}
          onChange={(order) => set({ [kind]: inner[kind], order })}
          columns={columns.filter((column) => isTime(column.type) || isNumber(column.type))}
          placeholder={t`The column with the time`}
          invalid={!way.order}
          disabled={disabled}
        />
      )}
      {divided === "by" && (
        <ColumnsSelect
          value={list(way.by)}
          onChange={(by) => set({ [kind]: inner[kind], by })}
          columns={columns}
          placeholder={t`Add a key column`}
          disabled={disabled}
        />
      )}
    </div>
  );
}

const KINDS = ["int", "float", "choice"];
const range = (values: Value) => {
  const kind = KINDS.find((key) => key in values) ?? "float";
  const given = list(values[kind]);
  return kind === "choice" ? given.join(", ") : t`${given[0] ?? ""} to ${given.at(-1) ?? ""}`;
};

/** A search with the values that the engine usually tries, or with ones of its own. */
function TuneField({ node, value, set, disabled }: FieldProps) {
  const { step } = useSteps(node);
  const estimators = useOptions("train", "estimator");
  const presets = useOptions(node.type, "preset");
  const inner = value as Value | undefined;
  const auto = COMPARING.has(node.type);
  const known = estimators.find((item) => item.value === node.value.estimator)?.space ?? {};
  const fixed = Object.keys((node.value.params ?? {}) as Value);
  const usual = Object.fromEntries(Object.entries(known).filter(([name]) => !fixed.includes(name)));
  const open = Object.keys(usual).length > 0;
  const number = step?.params.find((item) => item.type === "int" || item.type === "float");
  const first = open ? usual : { [number?.name ?? ""]: { [number?.type ?? "int"]: [1, 10] } };
  const space = (inner?.space ?? {}) as Record<string, Value>;
  const own = Object.keys(space).length > 0;
  if (!inner) {
    const trials = presets.find((item) => item.value === textOf(node.value.preset, "quick"))?.trials;
    return (
      <div className="space-y-2">
        {auto && (
          <p className="text-sm text-muted-foreground">
            {trials ? t`The preset tries ${trials} sets of parameters for each algorithm.` : t`The preset tries none.`}
          </p>
        )}
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={disabled}
          onClick={() => set({ trials: trials || 20, ...(open || auto ? {} : { space: first }) })}
        >
          <PlusIcon /> {auto && trials ? t`Change the search` : t`Search for good parameters`}
        </Button>
      </div>
    );
  }
  return (
    <div className="space-y-3 rounded-lg border bg-secondary-background p-3">
      <div className="flex items-center gap-2 text-sm">
        <TextInput
          type="number"
          value={valueShow(inner.trials ?? 20)}
          onCommit={(next) => set({ ...inner, trials: Number(next) || 20 })}
          className="w-18"
          aria-label={t`Trials`}
          disabled={disabled}
        />
        {auto ? t`each, for` : t`trials, for`}
        <TextInput
          value={textOf(inner.timeout)}
          onCommit={(next) => {
            const { timeout: _, ...rest } = inner;
            set(next ? { ...inner, timeout: next } : rest);
          }}
          placeholder={t`any time`}
          className="w-24"
          aria-label={t`Stop after`}
          disabled={disabled}
        />
        {!disabled && (
          <div className="ml-auto flex">
            <IconButton label={t`Remove the search`} type="button" onClick={() => set(undefined)}>
              <Trash2Icon />
            </IconButton>
          </div>
        )}
      </div>
      {!own && !auto && open && (
        <>
          <dl className="space-y-1 text-xs">
            {Object.entries(usual).map(([name, values]) => (
              <div key={name} className="flex justify-between gap-3">
                <dt className="font-mono">{name}</dt>
                <dd className="text-muted-foreground tabular-nums">{range(values)}</dd>
              </div>
            ))}
          </dl>
          {!disabled && (
            <Button
              type="button"
              variant="link"
              size="sm"
              className="h-auto p-0 text-muted-foreground"
              onClick={() => set({ ...inner, space: usual })}
            >
              <Trans>Try other values</Trans>
            </Button>
          )}
        </>
      )}
      {auto && (
        <p className="text-xs text-muted-foreground">
          <Trans>Each algorithm tries its usual values.</Trans>
        </p>
      )}
      {(own || (!open && !auto)) && (
        <Rows
          entries={Object.entries(space)}
          onChange={(entries) => {
            const { space: _, ...rest } = inner;
            set(entries.length ? { ...inner, space: toMapping(entries) } : rest);
          }}
          add={t`Add a parameter`}
          fresh={() => ["", { float: [0.01, 0.3] }]}
          disabled={disabled}
          row={([param, values], update) => {
            const kind = KINDS.find((key) => key in values) ?? "float";
            return (
              <>
                <TextInput
                  value={param}
                  onCommit={(next) => update([next, values])}
                  aria-label={t`Parameter`}
                  disabled={disabled}
                />
                <Choice
                  className="w-28 shrink-0"
                  value={kind}
                  options={KINDS}
                  onChange={(next) => update([param, { [next]: next === "choice" ? ["a", "b"] : [1, 10] }])}
                  disabled={disabled}
                />
                <TextInput
                  value={list(values[kind]).join(", ")}
                  onCommit={(next) =>
                    update([param, { ...values, [kind]: next.split(",").map((item) => valueParse(item.trim())) }])
                  }
                  aria-label={t`Range`}
                  disabled={disabled}
                />
              </>
            );
          }}
        />
      )}
    </div>
  );
}

function MonotonicField({ value, set, columns, disabled }: FieldProps) {
  const entries = Object.entries((value ?? {}) as Record<string, string>);
  const numbers = columns.filter((column) => isNumber(column.type));
  return (
    <Rows
      entries={entries}
      onChange={(next) => set(next.length ? toMapping(next) : undefined)}
      add={t`Add a feature`}
      fresh={() => ["", "increasing"]}
      disabled={disabled}
      row={([feature, way], update) => (
        <>
          <ColumnSelect
            value={feature}
            onChange={(next) => update([next, way])}
            columns={numbers}
            placeholder={t`A feature`}
            disabled={disabled}
          />
          <Choice
            className="w-32 shrink-0"
            value={way}
            options={["increasing", "decreasing"]}
            onChange={(next) => update([feature, next])}
            disabled={disabled}
          />
        </>
      )}
    />
  );
}

function WeightField({ value, set, columns, disabled, invalid, id }: FieldProps) {
  return (
    <div className="flex items-center gap-2">
      <ColumnSelect
        id={id}
        value={textOf(value)}
        onChange={set}
        columns={columns.filter((column) => isNumber(column.type))}
        placeholder={t`Every row counts the same`}
        disabled={disabled}
        invalid={invalid}
      />
      {textOf(value) && !disabled && (
        <Button type="button" variant="ghost" size="sm" onClick={() => set(undefined)}>
          <Trans>Clear</Trans>
        </Button>
      )}
    </div>
  );
}

/** Clusters are found by distances, which need numbers of the same size. The trees that find odd rows do not. */
const SCALED: Record<string, boolean> = { train_clusters: true, train_anomalies: false };

/** How the columns become numbers. A single algorithm says whether numbers need the same size. */
function PrepareField({ node, columns, disabled }: FieldProps) {
  const estimators = useOptions("train", "estimator");
  const known = estimators.find((item) => item.value === node.value.estimator);
  const scaled = node.type === "train" ? (known?.scaled ?? false) : SCALED[node.type];
  return <FeaturesTable node={node} columns={columns} scaled={scaled} disabled={disabled} />;
}

const BEST = 20;

/** How many of the prepared columns the model learns from. */
function SelectField({ value, set, disabled, id }: FieldProps) {
  const kind = value === undefined ? "all" : value === "useful" ? "useful" : "best";
  return (
    <div className="flex items-center gap-2">
      <Choice
        id={id}
        value={kind}
        options={[
          { value: "all", label: t`Learn from all of them` },
          { value: "useful", label: t`Those that say more than chance` },
          { value: "best", label: t`The best ones` },
        ]}
        onChange={(next) => set(next === "all" ? undefined : next === "best" ? BEST : next)}
        disabled={disabled}
      />
      {kind === "best" && (
        <TextInput
          type="number"
          value={valueShow(value)}
          onCommit={(next) => set(Math.max(Math.round(Number(next)), 1) || BEST)}
          aria-label={t`How many`}
          className="w-24 shrink-0"
          disabled={disabled}
        />
      )}
    </div>
  );
}

const PATIENCE = 50;

/** Whether boosted trees find out by themselves how many of them are enough. */
function StoppingField({ value, set, disabled, id }: FieldProps) {
  return (
    <div className="flex h-9 items-center gap-3 text-sm">
      <Switch
        id={id}
        checked={value !== undefined}
        onCheckedChange={(on) => set(on ? PATIENCE : undefined)}
        disabled={disabled ?? false}
      />
      {value !== undefined && (
        <Trans>
          after
          <TextInput
            type="number"
            value={valueShow(value)}
            onCommit={(next) => set(Math.max(Math.round(Number(next)), 1) || PATIENCE)}
            aria-label={t`Trees without a gain`}
            className="w-20"
            disabled={disabled}
          />
          trees without a gain
        </Trans>
      )}
    </div>
  );
}

/** What a forecast sees differently. */
export const FORECAST_FIELDS: Record<string, (props: FieldProps) => ReactNode> = {
  target: (props) => <NumberField {...props} />,
  time: (props) => <TimeField {...props} />,
  series: (props) => <RoleField {...props} />,
  known: (props) => <RoleField {...props} />,
  observed: (props) => <RoleField {...props} />,
  holidays: (props) => <HolidaysField {...props} />,
  lags: (props) => <NumbersField {...props} />,
  windows: (props) => <NumbersField {...props} />,
  blend: (props) => <BlendField {...props} />,
  interval: (props) => <RangeField {...props} />,
};

export const TRAIN_FIELDS: Record<string, (props: FieldProps) => ReactNode> = {
  estimator: (props) => <EstimatorField {...props} />,
  algorithm: (props) => <Cards {...props} />,
  clusters: (props) => <ClustersField {...props} />,
  names: (props) => <NamesField {...props} />,
  preset: (props) => <PresetField {...props} />,
  algorithms: (props) => <AlgorithmsField {...props} />,
  metric: (props) => <MetricField {...props} />,
  metrics: (props) => <MetricsField {...props} />,
  validation: (props) => <ValidationField {...props} />,
  tune: (props) => <TuneField {...props} />,
  prepare: (props) => <PrepareField {...props} />,
  select: (props) => <SelectField {...props} />,
  early_stopping: (props) => <StoppingField {...props} />,
  monotonic: (props) => <MonotonicField {...props} />,
  weight: (props) => <WeightField {...props} />,
};

/** The order in which people decide about a model. What is not named comes behind it. */
export const TRAIN_ORDER = [
  "target",
  "time",
  "series",
  "horizon",
  "every",
  "known",
  "observed",
  "holidays",
  "task",
  "estimator",
  "algorithm",
  "clusters",
  "share",
  "function",
  "preset",
  "algorithms",
  "ensemble",
  "blend",
  "features",
  "exclude",
  "prepare",
  "select",
  "params",
  "early_stopping",
  "tune",
  "validation",
  "backtests",
  "metric",
];
/** What few models need. It is folded, and says how much of it is set. */
export const TRAIN_MORE = [
  "balance",
  "weight",
  "monotonic",
  "calibrate",
  "interval",
  "missing",
  "aggregate",
  "gap",
  "season",
  "lags",
  "windows",
  "learning_curve",
  "seed",
];
/** The settings that only make sense for one task. */
export const TRAIN_TASK: Record<string, string> = {
  balance: "classification",
  calibrate: "classification",
  interval: "regression",
};

/** Whether trees are added one after the other, so that they can stop. An algorithm that is compared may do so. */
export const isBoosted = (node: FieldProps["node"]) =>
  node.type !== "train" || /^(lightgbm|xgboost|catboost)\./.test(textOf(node.value.estimator));

export const SetCount = ({ count }: { count: number }) =>
  count > 0 ? (
    <Badge variant="secondary" className="ml-2 tabular-nums">
      <Trans>{count} set</Trans>
    </Badge>
  ) : null;
