import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FolderIcon, FolderOpenIcon, Table2Icon, XIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  codeRead,
  codeSwitch,
  DATA,
  edgeAdd,
  edgeDelete,
  isLazy,
  isSingle,
  type FlowNode,
  nameFree,
  nodeRename,
  nodeSet,
  pluginOf,
  portRename,
  type Slot,
  tableOf,
  tableWrite,
  useFlowDocument,
  useFlowGraph,
  type Value,
} from "@/entities/flow";
import {
  connectionBrowseOptions,
  connectionListOptions,
  type Diagnostic,
  errorText,
  poolListOptions,
} from "@/shared/api";
import { word } from "@/shared/i18n";
import { Combobox, EmptyState, IconButton } from "@/shared/kit";
import { bytes } from "@/shared/lib/format";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@datenstrecke/ui/components/accordion";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import { Popover, PopoverContent, PopoverTrigger } from "@datenstrecke/ui/components/popover";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Switch } from "@datenstrecke/ui/components/switch";
import { Textarea } from "@datenstrecke/ui/components/textarea";

import { isNumber, isTime, useColumnsOf } from "../model/context";
import { type FieldProps, TRAINING, UNLABELED, useSteps } from "../model/field";
import {
  formatOption,
  incrementalSet,
  isSeveral,
  type PlaceKind,
  placeKind,
  placeKindOf,
  placeMove,
} from "../model/place";
import { nodeSchema, optionsOf, resolved, useFlowSchema } from "../model/schema";
import { useVariables } from "../model/variables";
import { labelled, UNSET, VALUES } from "../model/words";
import { FairnessField } from "./FairnessField";
import { FieldRow } from "./FieldRow";
import { LabelFields } from "./LabelFields";
import { ForeignField, SharedField } from "./SharingFields";
import { SingleForm } from "./SingleForm";
import { TableEditor } from "./TableEditor";
import {
  Choice,
  ColumnSelect,
  ColumnsSelect,
  DataSelect,
  Rows,
  TextInput,
  toMapping,
  valueParse,
  valueShow,
} from "./inputs";
import { OverridesField } from "./OverridesField";
import { ProfitField } from "./ProfitField";
import { RequestField } from "./RequestField";
import {
  FORECAST_FIELDS,
  isBoosted,
  SetCount,
  TRAIN_FIELDS,
  TRAIN_MORE,
  TRAIN_ORDER,
  TRAIN_TASK,
  useTask,
} from "./TrainFields";
import { textOf } from "@/shared/lib/text";

/** Fields that every transform accepts. They come last and folded, because defaults are right for most. */
const COMMON = ["group", "rebuild", "enabled", "pool", "timeout", "retries"];
const HIDDEN = new Set(["type", "description", "inputs", "outputs", "ops", "code", ...COMMON]);
const MULTILINE = new Set(["query"]);
const NAME = /^[a-z][a-z0-9_]*$/;

/** Stands in a list of values for a setting that is not there. */
const NOTHING = "-";

const LABELS: Record<string, string> = {
  aggregate: t`Several rows in one step`,
  blend: t`Best three together`,
  every: t`One step is`,
  gap: t`Skipped steps`,
  history: t`Keep the past`,
  horizon: t`Steps to look ahead`,
  known: t`Known in advance`,
  lags: t`Last values`,
  missing: t`Steps without a value`,
  observed: t`Only known afterwards`,
  series: t`One series for each`,
  time: t`Date or time`,
  windows: t`Moving windows`,
  balance: t`Rare classes`,
  calibrate: t`Probabilities`,
  clusters: t`Number of clusters`,
  ensemble: t`Best ones together`,
  interval: t`Prediction interval`,
  metrics: t`More metrics`,
  monotonic: t`Monotonic features`,
  names: t`Names of the clusters`,
  order: t`Order by time`,
  preset: t`What to compare`,
  prepare: t`How they become numbers`,
  select: t`Prepared columns`,
  share: t`Expected share`,
  early_stopping: t`Stop early`,
  weight: t`Weight of a row`,
  by: t`Key columns`,
  into: t`Parts`,
  keys: t`Key columns`,
  tune: t`Hyperparameter search`,
  rebuild: t`Rebuild`,
  reasons: t`Reasons for each row`,
  overrides: t`Rules that override the model`,
  groups: t`Metrics by group`,
  explain: t`Explain the model`,
  recorded: t`Measure recorded predictions`,
  learning_curve: t`Learning curve`,
};
const labelOf = (name: string) => LABELS[name] ?? labelled(name);
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

function PathField({ node, value, set, disabled, invalid, id }: FieldProps) {
  const { project, query, env } = useEnvironment();
  const [open, setOpen] = useState(false);
  const [prefix, setPrefix] = useState("");
  const connection = textOf(node.value.connection);
  const { data, error, isFetching } = useQuery({
    ...connectionBrowseOptions({ path: { project, name: connection }, query: { ...query, prefix } }),
    enabled: open && connection !== "",
    retry: false,
  });
  const up = prefix.split("/").slice(0, -1).join("/");
  return (
    <div className="flex gap-2">
      <TextInput
        id={id}
        value={textOf(value)}
        onCommit={set}
        placeholder="events/*.parquet"
        disabled={disabled}
        invalid={invalid}
      />
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button type="button" variant="outline" disabled={disabled || !connection}>
            <FolderOpenIcon /> <Trans>Browse</Trans>
          </Button>
        </PopoverTrigger>
        <PopoverContent align="end" className="max-h-80 w-80 overflow-auto p-1">
          <p className="px-2 py-1.5 font-mono text-xs text-muted-foreground">
            {connection}/{prefix}
          </p>
          {prefix && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="w-full justify-start"
              onClick={() => setPrefix(up)}
            >
              ..
            </Button>
          )}
          {isFetching && !data && <Skeleton className="m-2 h-6" />}
          {error && <p className="p-2 text-sm text-destructive-ink">{errorText(error)}</p>}
          {data?.entries.map((entry) => (
            <Button
              key={entry.path}
              type="button"
              variant="ghost"
              size="sm"
              className="w-full justify-start font-mono text-[0.8125rem] font-normal"
              onClick={() => {
                if (entry.kind === "directory") return setPrefix(entry.path);
                set(entry.path);
                return setOpen(false);
              }}
            >
              {entry.kind === "directory" ? <FolderIcon /> : <Table2Icon />}
              <span className="truncate">{entry.name}</span>
              {entry.size !== null && (
                <span className="ml-auto text-xs text-muted-foreground">{bytes(entry.size)}</span>
              )}
            </Button>
          ))}
          {data?.entries.length === 0 && (
            <p className="p-2 text-sm text-muted-foreground">
              {connection === "project" ? t`No file uploaded yet. Drop one on the canvas.` : t`Nothing here in ${env}`}
            </p>
          )}
        </PopoverContent>
      </Popover>
    </div>
  );
}

/** The type of a connection. The built-in one holds the uploaded files. */
function useConnectionType() {
  const { path } = useEnvironment();
  const { data } = useQuery(connectionListOptions({ path }));
  return (name: string) =>
    name === "project" ? "local" : data?.connections.find((item) => item.name === name)?.bindings[0]?.type;
}

function ConnectionField({ node, value, set, disabled, invalid, id }: FieldProps) {
  const { path } = useEnvironment();
  const { data } = useQuery(connectionListOptions({ path }));
  const typeOf = useConnectionType();
  const edit = useFlowDocument((state) => state.edit);
  /** Another kind of connection holds its rows in another kind of place. */
  const choose = (name: string) => {
    const from = placeKind(node.value);
    const to = placeKindOf(typeOf(name)) ?? from;
    if (from === to || (node.writer && to === "request")) return set(name);
    return edit((files) => placeMove(nodeSet(files, node.name, ["connection"], name), node.name, from, to));
  };
  const options = [
    ...(data?.connections ?? []).map((item) => ({
      value: item.name,
      hint: item.bindings.map((binding) => binding.kind).join(", ") || t`not bound`,
    })),
    { value: "project", hint: t`uploaded files` },
  ];
  return (
    <Combobox
      free
      id={id}
      value={textOf(value)}
      onChange={choose}
      options={options}
      placeholder={t`Choose a connection`}
      disabled={disabled}
      invalid={invalid}
    />
  );
}

function FunctionField({ node, value, set, disabled, invalid, id }: FieldProps) {
  const { project } = useEnvironment();
  const { steps, step } = useSteps(node);
  const trains = node.type === "train_python";
  return (
    <>
      <Combobox
        free
        id={id}
        value={textOf(value)}
        onChange={set}
        options={(steps ?? []).map((item) => ({ value: item.function, hint: item.description }))}
        placeholder={trains ? "steps.models:fit" : "steps.features:my_function"}
        disabled={disabled}
        invalid={invalid}
      />
      {step && (
        <p className="text-sm text-muted-foreground">
          {step.description}{" "}
          <Link
            to="/projects/$project/files"
            params={{ project }}
            search={{ path: step.file, line: step.line }}
            className="text-info-ink hover:underline"
          >
            <Trans>Open {step.file}</Trans>
          </Link>
          {!trains && Object.keys(step.inputs).length > 0 && ` · ${t`reads ${Object.keys(step.inputs).join(", ")}`}`}
        </p>
      )}
      {steps?.length === 0 && (
        <p className="text-sm text-muted-foreground">
          {trains
            ? t`Add a function to the steps folder first. It takes the features as pl.DataFrame and the labels as pl.Series, and returns a fitted BaseEstimator.`
            : t`Add a function with type hints to the steps folder first.`}
        </p>
      )}
    </>
  );
}

const PortName = ({ slot }: { slot: Slot }) => (
  <span
    className="flex h-9 w-28 shrink-0 items-center truncate font-mono text-[0.8125rem]"
    title={slot.kind ? t`Takes a ${word(slot.kind)}` : undefined}
  >
    {slot.port}
    {slot.required && !slot.data && <span className="text-destructive-ink">*</span>}
  </span>
);

/**
 * The inputs and outputs of a transform: each port with the dataset on it. These two lists are the only
 * places where a transform names datasets, so every wire on the canvas is one row here.
 */
function Wiring({ node, errors, disabled }: { node: FlowNode; errors: Diagnostic[]; disabled?: boolean | undefined }) {
  const edit = useFlowDocument((state) => state.edit);
  const graph = useFlowGraph();
  const written = node.outputs.flatMap((slot) => (slot.data ? [slot.data] : []));
  const own = (side: string) => errors.filter((item) => item.field === side || item.field.startsWith(`${side}.`));
  const wire = (port: string, data: string) =>
    edit((files) => edgeAdd(files, data, node.name, port), `${node.name}.inputs`);
  const unwire = (port: string) => edit((files) => edgeDelete(files, node.name, port), `${node.name}.inputs`);
  /** A new name for what a port writes. The dataset keeps its settings and everything that reads it follows. */
  const write = (slot: Slot, name: string) => {
    if (!NAME.test(name) || graph.byName[name]) return;
    edit(
      (files) =>
        slot.data && graph.byName[slot.data]
          ? nodeRename(files, slot.data, name)
          : nodeSet(files, node.name, ["outputs"], { ...(node.value.outputs as object), [slot.port]: name }),
      `${node.name}.outputs`,
    );
  };
  return (
    <>
      <FieldRow
        label={t`Inputs`}
        hint={
          node.type === "python"
            ? t`Each input is an argument of the function`
            : node.more
              ? t`Each input has a port. Joins and SQL read an input by the name of its port`
              : undefined
        }
        errors={own("inputs")}
      >
        <div className="space-y-2">
          {node.inputs.map((slot) => (
            <div key={slot.port} className="flex items-center gap-2">
              {slot.fixed ? (
                <PortName slot={slot} />
              ) : (
                <TextInput
                  value={slot.port}
                  onCommit={(next) =>
                    NAME.test(next) &&
                    edit((files) => portRename(files, node.name, slot.port, next), `${node.name}.inputs`)
                  }
                  className="w-28 shrink-0"
                  aria-label={t`Port`}
                  disabled={disabled}
                />
              )}
              <DataSelect
                value={slot.data}
                onChange={(data) => wire(slot.port, data)}
                kind={slot.kind}
                except={written}
                placeholder={slot.required ? t`Choose a ${slot.kind ?? "dataset"}` : t`None`}
                invalid={slot.required && !slot.data}
                disabled={disabled}
              />
              {!disabled && slot.data && !(slot.fixed && slot.required) && (
                <IconButton label={t`Remove the input ${slot.port}`} type="button" onClick={() => unwire(slot.port)}>
                  <XIcon />
                </IconButton>
              )}
            </div>
          ))}
          {node.more && !disabled && (
            <DataSelect
              value=""
              onChange={(data) => data && wire("+", data)}
              kind={node.more.kind}
              except={written}
              placeholder={t`Add an input…`}
            />
          )}
          {node.inputs.length === 0 && !node.more && (
            <p className="text-sm text-muted-foreground">
              <Trans>It reads nothing.</Trans>
            </p>
          )}
        </div>
      </FieldRow>
      <FieldRow
        label={t`Outputs`}
        hint={t`The datasets it writes. A name that is new here is a new dataset`}
        errors={own("outputs")}
      >
        <div className="space-y-2">
          {node.outputs.map((slot) => (
            <div key={slot.port} className="flex items-center gap-2">
              <PortName slot={slot} />
              <TextInput
                value={slot.data}
                onCommit={(next) => write(slot, next)}
                placeholder={t`Name of the dataset`}
                aria-label={t`Dataset of the output ${slot.port}`}
                invalid={!slot.data}
                disabled={disabled}
              />
            </div>
          ))}
          {node.outputs.length === 0 && (
            <p className="text-sm text-muted-foreground">
              {node.type === "python"
                ? t`The type hints of its function say what it gives.`
                : t`It writes nothing yet.`}
            </p>
          )}
        </div>
      </FieldRow>
    </>
  );
}

/** Values of a mapping: Polars options, estimator parameters, or the settings of a step. */
function MappingField({ node, name, schema, value, set, disabled }: FieldProps) {
  const { step } = useSteps(node);
  const { data } = useFlowSchema();
  const estimators = optionsOf(nodeSchema("train", data?.$defs ?? {})?.properties?.estimator);
  const clusterers = optionsOf(nodeSchema("train_clusters", data?.$defs ?? {})?.properties?.algorithm);
  const entries = Object.entries((value ?? {}) as Value);
  const known =
    name !== "params"
      ? []
      : node.type === "train"
        ? (estimators.find((item) => item.value === node.value.estimator)?.params ?? [])
        : node.type === "train_clusters"
          ? (clusterers.find((item) => item.value === textOf(node.value.algorithm, "kmeans"))?.params ?? [])
          : node.type === "train_anomalies"
            ? (schema.options ?? []).filter((item) => typeof item === "string")
            : (step?.params.map((item) => item.name) ?? codeRead(textOf(node.value.code))?.params ?? []);
  const open = known.filter((item) => !entries.some(([key]) => key === item));
  return (
    <Rows
      entries={entries}
      onChange={(next) => set(next.length ? toMapping(next) : undefined)}
      add={t`Add`}
      fresh={() => [open[0] ?? "", ""]}
      disabled={disabled}
      row={([key, inner], update) => (
        <>
          <Combobox
            free
            value={key}
            onChange={(next) => update([next, inner])}
            options={[...new Set([...known, key])]
              .filter(Boolean)
              .map((item) => ({ value: item, hint: step?.params.find((param) => param.name === item)?.type ?? "" }))}
            placeholder={t`Name`}
            disabled={disabled}
          />
          <TextInput
            value={valueShow(inner)}
            onCommit={(next) => update([key, valueParse(next)])}
            aria-label={t`Value of ${key}`}
            disabled={disabled}
          />
        </>
      )}
    />
  );
}

/** The parts of a split. Each part is an output port, so a part that comes or goes takes its dataset along. */
function PartsField({ node, value, disabled }: FieldProps) {
  const edit = useFlowDocument((state) => state.edit);
  const graph = useFlowGraph();
  const entries = Object.entries((value ?? {}) as Record<string, number>);
  const outputs = (node.value.outputs ?? {}) as Record<string, string>;
  const stem = textOf((node.value.inputs as Value | undefined)?.[DATA]) || node.name;
  const save = (next: [string, number][]) => {
    const taken = [...graph.nodes.map((item) => item.name), ...Object.values(outputs)];
    const wired: Record<string, string> = {};
    next.forEach(([part], index) => {
      // A part that only got another name keeps the dataset at its place.
      const before = entries[index]?.[0];
      const kept =
        outputs[part] ??
        (next.length === entries.length && before && !next.some(([name]) => name === before)
          ? outputs[before]
          : undefined);
      wired[part] = kept ?? nameFree(`${stem}_${part}`, [...taken, ...Object.values(wired)]);
    });
    edit(
      (files) => nodeSet(nodeSet(files, node.name, ["into"], toMapping(next)), node.name, ["outputs"], wired),
      `${node.name}.into`,
    );
  };
  return (
    <Rows
      entries={entries}
      onChange={save}
      add={t`Add a part`}
      fresh={() => [`part_${entries.length + 1}`, 0]}
      disabled={disabled}
      row={([part, fraction], update) => (
        <>
          <TextInput
            value={part}
            onCommit={(next) => NAME.test(next) && update([next, fraction])}
            aria-label={t`Part name`}
            disabled={disabled}
          />
          <TextInput
            type="number"
            value={String(fraction)}
            onCommit={(next) => update([part, Number(next)])}
            aria-label={t`Fraction`}
            className="w-24 shrink-0"
            disabled={disabled}
          />
        </>
      )}
    />
  );
}

function RulesField({ value, set, columns, disabled, id }: FieldProps) {
  const variables = useVariables();
  return <OverridesField value={value} set={set} columns={columns} variables={variables} disabled={disabled} id={id} />;
}

/** Controls that know more than the schema says. Everything else follows from the type of the field. */
const SPECIAL: Record<string, (props: FieldProps) => ReactNode> = {
  connection: (props) => <ConnectionField {...props} />,
  path: (props) => <PathField {...props} />,
  function: (props) => <FunctionField {...props} />,
  into: (props) => <PartsField {...props} />,
  ...TRAIN_FIELDS,
  order: ({ value, set, columns, disabled, invalid, id }) => (
    <ColumnSelect
      id={id}
      value={textOf(value)}
      onChange={(next) => set(next || undefined)}
      columns={columns.filter((column) => isTime(column.type) || isNumber(column.type))}
      placeholder={t`Rows are assigned by their keys or their position`}
      disabled={disabled}
      invalid={invalid}
    />
  ),
  overrides: (props) => <RulesField {...props} />,
  profit: ({ value, set, disabled }) => <ProfitField value={value} set={set} disabled={disabled} />,
  fairness: ({ value, set, columns, disabled, id }) => (
    <FairnessField value={value} set={set} columns={columns} disabled={disabled} id={id} />
  ),
  // A number, or a parameter that several transforms share.
  threshold: ({ value, set, disabled, invalid, id }) => (
    <TextInput
      id={id}
      value={valueShow(value)}
      onCommit={(next) => set(next === "" ? undefined : valueParse(next))}
      placeholder="0.5"
      disabled={disabled}
      invalid={invalid}
    />
  ),
  target: ({ value, set, columns, disabled, invalid, id }) => (
    <ColumnSelect
      id={id}
      value={textOf(value)}
      onChange={set}
      columns={columns}
      disabled={disabled}
      invalid={invalid}
    />
  ),
};

function Control(props: FieldProps) {
  const { node, name, schema, value, set, columns, disabled, invalid, id } = props;
  // The name of a field says nothing about it when a plugin has chosen it.
  const own = node.type === "train_forecast" ? FORECAST_FIELDS[name] : undefined;
  const special = pluginOf(node.type) ? undefined : (own ?? SPECIAL[name]);
  if (special) return special(props);
  if (schema.enum)
    return (
      <Choice
        id={id}
        value={textOf(value ?? schema.default ?? (UNSET[name] && NOTHING))}
        options={[
          ...(UNSET[name] ? [{ value: NOTHING, label: UNSET[name] }] : []),
          ...schema.enum.map((item) => ({ value: item, label: VALUES[name]?.[item] ?? item.replaceAll("_", " ") })),
        ]}
        onChange={(next) => set(next === NOTHING ? undefined : next)}
        disabled={disabled}
        invalid={invalid}
      />
    );
  if (schema.type === "boolean")
    return (
      <Switch id={id} checked={Boolean(value ?? schema.default)} onCheckedChange={set} disabled={disabled ?? false} />
    );
  if (schema.type === "integer" || schema.type === "number")
    return (
      <TextInput
        id={id}
        type="number"
        value={valueShow(value ?? schema.default)}
        onCommit={(next) => set(next === "" ? undefined : Number(next))}
        disabled={disabled}
        invalid={invalid}
      />
    );
  if (schema.type === "array")
    return (
      <ColumnsSelect
        id={id}
        value={list(value)}
        onChange={(next) => set(next.length ? next : undefined)}
        columns={columns}
        disabled={disabled}
      />
    );
  if (schema.type === "object") return <MappingField {...props} />;
  if (schema.format === "column")
    return (
      <ColumnSelect
        id={id}
        value={textOf(value)}
        onChange={set}
        columns={columns}
        disabled={disabled}
        invalid={invalid}
      />
    );
  if (MULTILINE.has(name))
    return (
      <Textarea
        id={id}
        spellCheck={false}
        rows={8}
        className="font-mono text-[0.8125rem] md:text-[0.8125rem]"
        value={textOf(value)}
        onChange={(event) => set(event.target.value)}
        disabled={disabled}
        aria-invalid={invalid}
      />
    );
  return (
    <TextInput
      id={id}
      value={textOf(value)}
      onCommit={(next) => set(next === "" && schema.default !== undefined ? undefined : next)}
      placeholder={textOf(schema.default)}
      disabled={disabled}
      invalid={invalid}
    />
  );
}

type Props = {
  node: FlowNode;
  errors: Diagnostic[];
  disabled?: boolean | undefined;
  children?: ReactNode;
};

/** The form of a dataset or of a transform. `children` stand after the fields that a transform needs. */
export function NodeForm(props: Props) {
  return props.node.role === "dataset" ? <DatasetForm {...props} /> : <TransformForm {...props} />;
}

function Description({
  node,
  set,
  disabled,
}: {
  node: FlowNode;
  set: (value: unknown) => void;
  disabled?: boolean | undefined;
}) {
  return (
    <FieldRow id={`${node.name}-description`} label={t`Description`}>
      <Textarea
        id={`${node.name}-description`}
        rows={1}
        value={textOf(node.value.description)}
        onChange={(event) => set(event.target.value || undefined)}
        onBlur={(event) => event.target.value !== event.target.value.trim() && set(event.target.value.trim())}
        placeholder={
          node.role === "dataset" ? t`What these rows are, as Markdown` : t`What this transform does, as Markdown`
        }
        className="min-h-9 py-1.5"
        disabled={disabled}
      />
    </FieldRow>
  );
}

function Group({
  node,
  set,
  errors,
  disabled,
}: {
  node: FlowNode;
  set: (value: unknown) => void;
  errors: Diagnostic[];
  disabled?: boolean | undefined;
}) {
  return (
    <FieldRow
      id={`${node.name}-group`}
      label={t`Group`}
      hint={t`Draws a frame around the nodes that share it`}
      errors={errors}
    >
      <TextInput
        id={`${node.name}-group`}
        value={textOf(node.value.group)}
        onCommit={(next) => set(next || undefined)}
        disabled={disabled}
      />
    </FieldRow>
  );
}

/** The form of a transform, generated from the JSON Schema of its type. Its ports come first. */
function TransformForm({ node, errors, disabled, children }: Props) {
  const { data: root, isPending } = useFlowSchema();
  const { data: pools } = useQuery(poolListOptions());
  const columnsOf = useColumnsOf();
  const edit = useFlowDocument((state) => state.edit);
  const { allowed } = useEnvironment();
  const task = useTask(node);
  const definitions = root?.$defs ?? {};
  const schema = nodeSchema(node.type, definitions);
  /** Of a python transform: whether its code stands in the flow. */
  const inline = node.value.code !== undefined;
  if (isPending) return <Skeleton className="h-64" />;
  if (!schema?.properties)
    return (
      <EmptyState icon={Table2Icon} title={t`Unknown type`}>
        <Trans>Set `type` in the YAML.</Trans>
      </EmptyState>
    );

  const columns = columnsOf(node.inputs.find((slot) => slot.port === DATA)?.data);
  const required = new Set(schema.required ?? []);
  const set = (name: string) => (value: unknown) =>
    edit((files) => nodeSet(files, node.name, [name], value), `${node.name}.${name}`);
  const own = (name: string) => errors.filter((item) => item.field === name || item.field.startsWith(`${name}.`));
  /** A transform that is one op has the form of the op. */
  const single = isSingle(node.type);
  const shown = single
    ? []
    : Object.keys(schema.properties).filter(
        (name) =>
          !HIDDEN.has(name) &&
          !(name === "function" && inline) &&
          !(name === "early_stopping" && node.value[name] === undefined && !isBoosted(node)),
      );
  const field = (name: string) => {
    const inner = resolved(schema.properties?.[name] ?? {}, definitions);
    const found = own(name);
    const id = `${node.name}-${name}`;
    return (
      <FieldRow
        key={name}
        id={id}
        label={labelOf(name)}
        hint={inner.description}
        required={required.has(name)}
        errors={found}
      >
        <Control
          node={node}
          name={name}
          schema={inner}
          value={node.value[name]}
          set={set(name)}
          columns={columns}
          disabled={disabled}
          invalid={found.length > 0}
          id={id}
        />
      </FieldRow>
    );
  };
  const training = TRAINING.has(node.type);
  const place = (name: string) => (TRAIN_ORDER.includes(name) ? TRAIN_ORDER.indexOf(name) : TRAIN_ORDER.length);
  // A model without a target has so few settings that none has to be folded.
  const folded = training && !UNLABELED.has(node.type);
  const more = folded
    ? TRAIN_MORE.filter(
        (name) =>
          shown.includes(name) &&
          (node.value[name] !== undefined || !task || !TRAIN_TASK[name] || TRAIN_TASK[name] === task),
      )
    : [];
  const main = training
    ? shown.filter((name) => !folded || !TRAIN_MORE.includes(name)).toSorted((a, b) => place(a) - place(b))
    : shown;
  const first = training ? [] : main.filter((name) => required.has(name));
  const rest = training ? main : main.filter((name) => !required.has(name));
  const pool = textOf(node.value.pool, "default");
  // A new version of a model is a decision, so these run only on request unless they are told otherwise.
  const usual = training ? "explicit" : "auto";
  return (
    <FieldGroup className="gap-5">
      <Description node={node} set={set("description")} disabled={disabled} />
      <Wiring node={node} errors={errors} disabled={disabled} />
      {single && <SingleForm node={node} errors={errors} disabled={disabled} />}
      {first.map(field)}
      {children}
      {rest.map(field)}
      {node.type === "python" && !disabled && !allowed("code:write") && (
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto justify-start p-0 text-muted-foreground"
          onClick={() => edit((files) => codeSwitch(files, node.name, !inline))}
        >
          {inline ? t`Use a function of the project instead` : t`Write the code here instead`}
        </Button>
      )}
      <Accordion type="multiple" defaultValue={more.some((name) => own(name).length) ? ["fine"] : []}>
        {more.length > 0 && (
          <AccordionItem value="fine" className="border-b-0">
            <AccordionTrigger className="py-2 text-muted-foreground">
              <span>
                <Trans>Weights, limits and certainty</Trans>
                <SetCount count={more.filter((name) => node.value[name] !== undefined).length} />
              </span>
            </AccordionTrigger>
            <AccordionContent>
              <FieldGroup className="gap-5 pt-2">{more.map(field)}</FieldGroup>
            </AccordionContent>
          </AccordionItem>
        )}
        <AccordionItem value="more" className="border-b-0">
          <AccordionTrigger className="py-2 text-muted-foreground">
            <Trans>How it runs</Trans>
          </AccordionTrigger>
          <AccordionContent>
            <FieldGroup className="gap-5 pt-2">
              <FieldRow
                id={`${node.name}-enabled`}
                label={t`Part of a build`}
                hint={t`Off leaves it out of every build. What it wrote before stays, and what reads that goes on`}
                errors={own("enabled")}
              >
                <Switch
                  id={`${node.name}-enabled`}
                  checked={node.enabled}
                  onCheckedChange={(on) => set("enabled")(on ? undefined : false)}
                  disabled={disabled ?? false}
                />
              </FieldRow>
              <Group node={node} set={set("group")} errors={own("group")} disabled={disabled} />
              <FieldRow label={t`Pool`} hint={t`The workers that run this transform`} errors={own("pool")}>
                <Combobox
                  free
                  value={pool}
                  onChange={(next) => set("pool")(next === "default" ? undefined : next)}
                  options={(pools?.pools ?? [])
                    .filter((item) => item.name !== "interactive")
                    .map((item) => ({ value: item.name, hint: item.description }))}
                  disabled={disabled}
                />
              </FieldRow>
              <FieldRow label={t`Rebuild`} errors={own("rebuild")}>
                <Choice
                  value={textOf(node.value.rebuild ?? usual)}
                  options={[
                    { value: "auto", label: t`Whenever what it writes is stale` },
                    { value: "explicit", label: t`Only on request` },
                  ]}
                  onChange={(next) => set("rebuild")(next === usual ? undefined : next)}
                  disabled={disabled}
                />
              </FieldRow>
              <div className="grid grid-cols-2 gap-4">
                <FieldRow label={t`Timeout`} errors={own("timeout")}>
                  <TextInput
                    value={textOf(node.value.timeout)}
                    onCommit={(next) => set("timeout")(next || undefined)}
                    placeholder="30m"
                    disabled={disabled}
                  />
                </FieldRow>
                <FieldRow label={t`Extra attempts`} errors={own("retries")}>
                  <TextInput
                    type="number"
                    value={valueShow(node.value.retries ?? 2)}
                    onCommit={(next) => set("retries")(Number(next) === 2 ? undefined : Number(next))}
                    disabled={disabled}
                  />
                </FieldRow>
              </div>
            </FieldGroup>
          </AccordionContent>
        </AccordionItem>
      </Accordion>
    </FieldGroup>
  );
}

/** The fields that say where an external dataset lives. Removing the connection removes them all. */
const PLACE = [
  "connection",
  "dataset",
  "path",
  "table",
  "query",
  "request",
  "format",
  "file_column",
  "incremental",
  "options",
  "refresh",
  "mode",
  "keys",
];

/** What the link to another kind of place says. */
const MOVES: Record<PlaceKind, string> = {
  path: t`Use a file instead`,
  table: t`Use a database table instead`,
  request: t`Ask a web service instead`,
};

/**
 * The form of a dataset: what it is, and where it lives. In the store it needs nothing more.
 * In a connection it is read from there when no transform writes it, and written there otherwise.
 */
function DatasetForm({ node, errors, disabled }: Props) {
  const { data: root } = useFlowSchema();
  const edit = useFlowDocument((state) => state.edit);
  const columns = useColumnsOf()(node.name);
  const definitions = root?.$defs ?? {};
  const schema = definitions.Dataset?.properties ?? {};
  const set = (name: string) => (value: unknown) =>
    edit((files) => nodeSet(files, node.name, [name], value), `${node.name}.${name}`);
  const own = (name: string) => errors.filter((item) => item.field === name || item.field.startsWith(`${name}.`));
  const written = node.writer !== undefined;
  const kind = placeKind(node.value);
  const typeOf = useConnectionType();
  /** Another kind of place, unless the type of the connection says that this one is right. */
  const others = (["path", "table", "request"] as const).filter(
    (item) =>
      item !== kind && placeKindOf(typeOf(textOf(node.value.connection))) !== kind && !(written && item === "request"),
  );
  const format = kind === "table" ? undefined : formatOption(node.value, written);
  const options = (node.value.options ?? {}) as Value;
  const optionSet = (next: Value) => set("options")(Object.keys(next).length ? next : undefined);
  const control = (name: string, label = labelOf(name), required = false) => {
    const inner = resolved(schema[name] ?? {}, definitions);
    const found = own(name);
    const id = `${node.name}-${name}`;
    return (
      <FieldRow key={name} id={id} label={label} hint={inner.description} required={required} errors={found}>
        <Control
          node={node}
          name={name}
          schema={inner}
          value={node.value[name]}
          set={set(name)}
          columns={columns}
          disabled={disabled}
          invalid={found.length > 0}
          id={id}
        />
      </FieldRow>
    );
  };
  /** A snapshot is kept unless the node says otherwise. A file that is only read is scanned where it is. */
  const kept = written || kind !== "path" || Boolean(node.value.incremental);
  const stored = node.value.stored ?? kept;
  return (
    <FieldGroup className="gap-5">
      <Description node={node} set={set("description")} disabled={disabled} />
      <LabelFields node={node} set={set} own={own} disabled={disabled} />
      <FieldRow
        label={t`Where it lives`}
        hint={
          written
            ? t`${node.writer?.name ?? ""} writes it. In a connection it is written there once its checks have passed`
            : t`No transform writes it, so it is read from somewhere, or its rows stand in the flow`
        }
        errors={own("")}
      >
        <Choice
          value={node.typed ? "flow" : node.foreign ? "project" : node.external ? "connection" : "store"}
          options={[
            ...(written ? [{ value: "store", label: t`In the store, as a snapshot` }] : []),
            { value: "connection", label: t`In a connection` },
            ...(written
              ? []
              : [
                  { value: "project", label: t`In another project` },
                  { value: "flow", label: t`In the flow, typed in` },
                ]),
          ]}
          onChange={(next) =>
            edit((files) => {
              const away = [...PLACE, "values"].reduce(
                (result, name) => nodeSet(result, node.name, [name], undefined),
                files,
              );
              if (next === "store") return away;
              if (next === "project") return nodeSet(away, node.name, ["dataset"], "");
              if (next === "flow")
                return nodeSet(away, node.name, ["values"], { types: { column_1: "String" }, rows: [] });
              return nodeSet(nodeSet(away, node.name, ["connection"], "project"), node.name, ["path"], "");
            })
          }
          disabled={disabled}
        />
      </FieldRow>
      {node.typed && (
        <FieldRow label={t`Rows`} errors={own("values")}>
          <TableEditor
            className="max-h-96"
            table={tableOf(node.value.values)}
            onChange={(table) => set("values")(tableWrite(table))}
            disabled={disabled}
          />
        </FieldRow>
      )}
      {node.foreign && <ForeignField node={node} set={set} own={own} disabled={disabled} />}
      {node.external && !node.foreign && (
        <>
          {control("connection", t`Connection`, true)}
          {kind === "table" && control("table", t`Table`, !node.value.query)}
          {kind === "table" && !written && node.value.query !== undefined && control("query")}
          {kind === "path" && control("path", t`Path`, true)}
          {kind === "request" && (
            <RequestField key={node.name} node={node} errors={errors} definitions={definitions} disabled={disabled} />
          )}
          {!disabled &&
            others.map((item) => (
              <Button
                key={item}
                type="button"
                variant="link"
                size="sm"
                className="h-auto justify-start p-0 text-muted-foreground"
                onClick={() => edit((files) => placeMove(files, node.name, kind, item))}
              >
                {MOVES[item]}
              </Button>
            ))}
          {kind !== "table" && control("format")}
          {format && (
            <FieldRow id={`${node.name}-${format.name}`} label={format.label} hint={format.hint}>
              {format.choices ? (
                <Choice
                  id={`${node.name}-${format.name}`}
                  value={textOf(options[format.name], format.choices.unset)}
                  options={format.choices.options}
                  onChange={(next) => {
                    const { [format.name]: _, ...rest } = options;
                    optionSet(next === format.choices?.unset ? rest : { ...options, [format.name]: next });
                  }}
                  disabled={disabled}
                />
              ) : (
                <TextInput
                  id={`${node.name}-${format.name}`}
                  value={textOf(options[format.name])}
                  onCommit={(next) => {
                    const { [format.name]: _, ...rest } = options;
                    optionSet(next === "" ? rest : { ...options, [format.name]: next });
                  }}
                  disabled={disabled}
                />
              )}
            </FieldRow>
          )}
          {kind === "path" &&
            !written &&
            (isSeveral(textOf(node.value.path)) || node.value.file_column !== undefined) &&
            control("file_column", t`Column with the file`)}
          {kind === "path" && !written && (isSeveral(textOf(node.value.path)) || Boolean(node.value.incremental)) && (
            <FieldRow
              label={t`Read only what has changed`}
              hint={t`A build reads the files that are new or have changed, and keeps the rows of the others`}
              errors={own("incremental")}
            >
              <Switch
                checked={Boolean(node.value.incremental)}
                onCheckedChange={(on) =>
                  edit((files) =>
                    incrementalSet(
                      files,
                      node.name,
                      node.value,
                      on,
                      columns.map((column) => column.name),
                    ),
                  )
                }
                disabled={disabled ?? false}
              />
            </FieldRow>
          )}
          {written ? control("mode", t`When it is written`) : kind !== "path" && control("refresh", t`Read again`)}
          {written && node.value.mode === "merge" && control("keys", t`Key columns`, true)}
          <FieldRow label={t`Other options`} hint={schema.options?.description} errors={own("options")}>
            <MappingField
              node={node}
              name="options"
              schema={schema.options ?? {}}
              value={Object.fromEntries(Object.entries(options).filter(([name]) => name !== format?.name))}
              set={(next) =>
                optionSet({
                  ...(format && format.name in options ? { [format.name]: options[format.name] } : {}),
                  ...(next as Value | undefined),
                })
              }
              columns={columns}
              disabled={disabled}
              invalid={false}
              id={`${node.name}-options`}
            />
          </FieldRow>
        </>
      )}
      {(!written || (isLazy(node.type) && !node.external)) && (
        <FieldRow
          label={t`Keep a snapshot`}
          hint={written ? t`Off keeps no rows: what reads it reads through it` : t`Off reads it where it is, each time`}
          errors={own("stored")}
        >
          <Switch
            checked={Boolean(stored)}
            onCheckedChange={(on) =>
              // Without a snapshot there are no rows to keep.
              !on && node.value.incremental
                ? edit((files) => nodeSet(files, node.name, ["incremental"], undefined))
                : set("stored")(on === kept ? undefined : on)
            }
            disabled={disabled ?? false}
          />
        </FieldRow>
      )}
      {node.kind === "table" && (stored || Boolean(node.value.shared)) && (
        <SharedField node={node} set={set} own={own} disabled={disabled} />
      )}
      <Group node={node} set={set("group")} errors={own("group")} disabled={disabled} />
    </FieldGroup>
  );
}
