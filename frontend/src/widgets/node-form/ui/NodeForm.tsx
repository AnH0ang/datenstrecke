import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FolderIcon, FolderOpenIcon, PlusIcon, Table2Icon, XIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import {
  codeRead,
  codeSwitch,
  DATA,
  edgeAdd,
  edgeDelete,
  fileParse,
  type FlowNode,
  MANIFEST,
  nameFree,
  nodeRename,
  nodeSet,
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
  stepListOptions,
} from "@/shared/api";
import { Combobox, EmptyState, IconButton } from "@/shared/kit";
import { bytes } from "@/shared/lib/format";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/shared/ui/accordion";
import { Button } from "@/shared/ui/button";
import { FieldGroup } from "@/shared/ui/field";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { Skeleton } from "@/shared/ui/skeleton";
import { Switch } from "@/shared/ui/switch";
import { Textarea } from "@/shared/ui/textarea";

import { type ColumnInfo, useColumnsOf } from "../model/context";
import { nodeSchema, resolved, type Schema, useFlowSchema } from "../model/schema";
import { ESTIMATORS, METRICS } from "../model/words";
import { FairnessField } from "./FairnessField";
import { FieldRow } from "./FieldRow";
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
import { textOf } from "@/shared/lib/text";

/** Fields that every transform accepts. They come last and folded, because defaults are right for most. */
const COMMON = ["group", "rebuild", "enabled", "pool", "timeout", "retries"];
const HIDDEN = new Set(["type", "description", "inputs", "outputs", "ops", "code", ...COMMON]);
const MULTILINE = new Set(["query"]);
const NAME = /^[a-z][a-z0-9_]*$/;
/** The transforms whose results can be read through, without a snapshot of their own. */
const LAZY = new Set(["query", "sql", "python", "split", "predict", "sync"]);
/** The transforms that run only on request unless they are told otherwise: a new version of a model is a decision. */
const TRAINING = new Set(["train", "train_python"]);

const LABELS: Record<string, string> = {
  by: "Key columns",
  into: "Parts",
  keys: "Key columns",
  tune: "Hyperparameter search",
  rebuild: "Rebuild",
  reasons: "Reasons for each row",
  overrides: "Rules that override the model",
  groups: "Metrics by group",
  explain: "Explain the model",
  learning_curve: "Learning curve",
};
const labelOf = (name: string) => LABELS[name] ?? (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll("_", " ");
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** Names that an expression may use as ${…}. */
export function useVariables(): string[] {
  const manifest = useFlowDocument((state) => state.files[MANIFEST] ?? "");
  const params = (fileParse(manifest).value.params ?? {}) as Value;
  return ["run.date", ...Object.keys(params).map((name) => `params.${name}`)];
}

/** The Python functions that this transform can run: for a train_python transform the ones that fit an estimator. */
function useSteps(node: FlowNode) {
  const { path, branch } = useEnvironment();
  const trains = node.type === "train_python";
  const enabled = trains || node.type === "python";
  const { data } = useQuery({ ...stepListOptions({ path, query: { ref: branch } }), enabled });
  const steps = data?.steps.filter((item) => item.trains === trains);
  return { steps, step: steps?.find((item) => item.function === node.value.function) };
}

type FieldProps = {
  node: FlowNode;
  name: string;
  schema: Schema;
  value: unknown;
  set: (value: unknown) => void;
  columns: ColumnInfo[];
  disabled?: boolean | undefined;
  invalid: boolean;
  id: string;
};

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
            <FolderOpenIcon /> Browse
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
              className="w-full justify-start font-mono text-[13px] font-normal"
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
              {connection === "project" ? "No file uploaded yet. Drop one on the canvas." : `Nothing here in ${env}`}
            </p>
          )}
        </PopoverContent>
      </Popover>
    </div>
  );
}

function ConnectionField({ value, set, disabled, invalid, id }: FieldProps) {
  const { path } = useEnvironment();
  const { data } = useQuery(connectionListOptions({ path }));
  const options = [
    ...(data?.connections ?? []).map((item) => ({
      value: item.name,
      hint: item.bindings.map((binding) => binding.kind).join(", ") || "not bound",
    })),
    { value: "project", hint: "uploaded files" },
  ];
  return (
    <Combobox
      free
      id={id}
      value={textOf(value)}
      onChange={set}
      options={options}
      placeholder="Choose a connection"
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
            Open {step.file}
          </Link>
          {!trains && Object.keys(step.inputs).length > 0 && ` · reads ${Object.keys(step.inputs).join(", ")}`}
        </p>
      )}
      {steps?.length === 0 && (
        <p className="text-sm text-muted-foreground">
          {trains
            ? "Add a function to the steps folder first. It takes the features as pl.DataFrame and the labels as pl.Series, and returns a fitted BaseEstimator."
            : "Add a function with type hints to the steps folder first."}
        </p>
      )}
    </>
  );
}

const PortName = ({ slot }: { slot: Slot }) => (
  <span
    className="flex h-9 w-28 shrink-0 items-center truncate font-mono text-[13px]"
    title={slot.kind ? `Takes a ${slot.kind}` : undefined}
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
        label="Inputs"
        hint={
          node.type === "python"
            ? "Each input is an argument of the function"
            : node.more
              ? "Each input has a port. Joins and SQL read an input by the name of its port"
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
                  aria-label="Port"
                  disabled={disabled}
                />
              )}
              <DataSelect
                value={slot.data}
                onChange={(data) => wire(slot.port, data)}
                kind={slot.kind}
                except={written}
                placeholder={slot.required ? `Choose a ${slot.kind ?? "dataset"}` : "None"}
                invalid={slot.required && !slot.data}
                disabled={disabled}
              />
              {!disabled && slot.data && !(slot.fixed && slot.required) && (
                <IconButton label={`Remove the input ${slot.port}`} type="button" onClick={() => unwire(slot.port)}>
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
              placeholder="Add an input…"
            />
          )}
          {node.inputs.length === 0 && !node.more && <p className="text-sm text-muted-foreground">It reads nothing.</p>}
        </div>
      </FieldRow>
      <FieldRow
        label="Outputs"
        hint="The datasets it writes. A name that is new here is a new dataset"
        errors={own("outputs")}
      >
        <div className="space-y-2">
          {node.outputs.map((slot) => (
            <div key={slot.port} className="flex items-center gap-2">
              <PortName slot={slot} />
              <TextInput
                value={slot.data}
                onCommit={(next) => write(slot, next)}
                placeholder="Name of the dataset"
                aria-label={`Dataset of the output ${slot.port}`}
                invalid={!slot.data}
                disabled={disabled}
              />
            </div>
          ))}
          {node.outputs.length === 0 && (
            <p className="text-sm text-muted-foreground">
              {node.type === "python" ? "The type hints of its function say what it gives." : "It writes nothing yet."}
            </p>
          )}
        </div>
      </FieldRow>
    </>
  );
}

/** Values of a mapping: Polars options, estimator parameters, or the settings of a step. */
function MappingField({ node, name, value, set, disabled }: FieldProps) {
  const { step } = useSteps(node);
  const entries = Object.entries((value ?? {}) as Value);
  const known =
    name !== "params"
      ? []
      : node.type === "train"
        ? (ESTIMATORS.find((item) => item.value === node.value.estimator)?.params ?? [])
        : (step?.params.map((item) => item.name) ?? codeRead(textOf(node.value.code))?.params ?? []);
  const open = known.filter((item) => !entries.some(([key]) => key === item));
  return (
    <Rows
      entries={entries}
      onChange={(next) => set(next.length ? toMapping(next) : undefined)}
      add="Add"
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
            placeholder="Name"
            disabled={disabled}
          />
          <TextInput
            value={valueShow(inner)}
            onCommit={(next) => update([key, valueParse(next)])}
            aria-label={`Value of ${key}`}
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
      add="Add a part"
      fresh={() => [`part_${entries.length + 1}`, 0]}
      disabled={disabled}
      row={([part, fraction], update) => (
        <>
          <TextInput
            value={part}
            onCommit={(next) => NAME.test(next) && update([next, fraction])}
            aria-label="Part name"
            disabled={disabled}
          />
          <TextInput
            type="number"
            value={String(fraction)}
            onCommit={(next) => update([part, Number(next)])}
            aria-label="Fraction"
            className="w-24 shrink-0"
            disabled={disabled}
          />
        </>
      )}
    />
  );
}

/** How a model is measured: on rows that are held out, in folds, or on the dataset of the input `validation`. */
function ValidationField({ node, value, set, disabled }: FieldProps) {
  const wired = node.inputs.some((slot) => slot.port === "validation" && slot.data);
  const inner = (value ?? { holdout: 0.2 }) as Value;
  const kind = wired ? "input" : (Object.keys(inner)[0] ?? "holdout");
  const start: Value = { holdout: 0.2, folds: 5 };
  return (
    <div className="flex items-center gap-2">
      <Choice
        value={kind}
        options={[
          { value: "holdout", label: "Hold out a share" },
          { value: "folds", label: "Cross-validate" },
          ...(wired ? [{ value: "input", label: "The input validation" }] : []),
        ]}
        onChange={(next) => next !== "input" && set({ [next]: start[next] })}
        disabled={disabled || wired}
      />
      {wired ? (
        <span className="text-sm text-muted-foreground">Remove that input to measure another way</span>
      ) : (
        <TextInput
          type="number"
          value={valueShow(inner[kind])}
          onCommit={(next) => set({ [kind]: Number(next) })}
          aria-label={kind}
          className="w-24 shrink-0"
          disabled={disabled}
        />
      )}
    </div>
  );
}

function TuneField({ node, value, set, disabled }: FieldProps) {
  const { step } = useSteps(node);
  const inner = value as Value | undefined;
  const number = step?.params.find((item) => item.type === "int" || item.type === "float");
  const first =
    node.type === "train"
      ? { max_depth: { int: [2, 10] } }
      : { [number?.name ?? ""]: { [number?.type ?? "int"]: [1, 10] } };
  const space = (inner?.space ?? {}) as Record<string, Value>;
  if (!inner) {
    return (
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={disabled}
        onClick={() => set({ trials: 20, space: first })}
      >
        <PlusIcon /> Search for good parameters
      </Button>
    );
  }
  return (
    <div className="space-y-3 rounded-lg border p-3">
      <div className="flex items-center gap-2 text-sm">
        <TextInput
          type="number"
          value={valueShow(inner.trials ?? 20)}
          onCommit={(next) => set({ ...inner, trials: Number(next) || 20 })}
          className="w-20"
          aria-label="Trials"
          disabled={disabled}
        />{" "}
        trials
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="ml-auto"
          disabled={disabled}
          onClick={() => set(undefined)}
        >
          Remove
        </Button>
      </div>
      <Rows
        entries={Object.entries(space)}
        onChange={(entries) => set({ ...inner, space: toMapping(entries) })}
        add="Add a parameter"
        fresh={() => ["", { float: [0.01, 0.3] }]}
        disabled={disabled}
        row={([param, range], update) => {
          const kind = ["int", "float", "choice"].find((key) => key in range) ?? "float";
          return (
            <>
              <TextInput
                value={param}
                onCommit={(next) => update([next, range])}
                aria-label="Parameter"
                disabled={disabled}
              />
              <Choice
                className="w-28 shrink-0"
                value={kind}
                options={["int", "float", "choice"]}
                onChange={(next) => update([param, { [next]: next === "choice" ? ["a", "b"] : [1, 10] }])}
                disabled={disabled}
              />
              <TextInput
                value={list(range[kind]).join(", ")}
                onCommit={(next) =>
                  update([param, { ...range, [kind]: next.split(",").map((item) => valueParse(item.trim())) }])
                }
                aria-label="Range"
                disabled={disabled}
              />
            </>
          );
        }}
      />
    </div>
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
  validation: (props) => <ValidationField {...props} />,
  tune: (props) => <TuneField {...props} />,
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
  estimator: ({ value, set, disabled, invalid, id }) => (
    <Combobox
      free
      mono={false}
      id={id}
      value={textOf(value)}
      onChange={set}
      options={ESTIMATORS}
      disabled={disabled}
      invalid={invalid}
    />
  ),
  metric: ({ value, set, disabled, id }) => (
    <Combobox
      free
      id={id}
      value={textOf(value)}
      onChange={(next) => set(next || undefined)}
      options={METRICS.map((name) => ({ value: name }))}
      placeholder="The usual one for the task"
      disabled={disabled}
    />
  ),
};

function Control(props: FieldProps) {
  const { name, schema, value, set, columns, disabled, invalid, id } = props;
  const special = SPECIAL[name];
  if (special) return special(props);
  if (schema.enum)
    return (
      <Choice
        id={id}
        value={textOf(value ?? schema.default)}
        options={schema.enum}
        onChange={set}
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
  if (MULTILINE.has(name))
    return (
      <Textarea
        id={id}
        spellCheck={false}
        rows={8}
        className="font-mono text-[13px] md:text-[13px]"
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
    <FieldRow id={`${node.name}-description`} label="Description">
      <TextInput
        id={`${node.name}-description`}
        value={textOf(node.value.description)}
        onCommit={(next) => set(next || undefined)}
        placeholder={node.role === "dataset" ? "What these rows are" : "What this transform does"}
        className="font-sans text-sm md:text-sm"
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
      label="Group"
      hint="Draws a frame around the nodes that share it"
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
  const definitions = root?.$defs ?? {};
  const schema = nodeSchema(node.type, definitions);
  /** Of a python transform: whether its code stands in the flow. */
  const inline = node.value.code !== undefined;
  if (isPending) return <Skeleton className="h-64" />;
  if (!schema?.properties)
    return (
      <EmptyState icon={Table2Icon} title="Unknown type">
        Set `type` in the YAML.
      </EmptyState>
    );

  const columns = columnsOf(node.inputs.find((slot) => slot.port === DATA)?.data);
  const required = new Set(schema.required ?? []);
  const set = (name: string) => (value: unknown) =>
    edit((files) => nodeSet(files, node.name, [name], value), `${node.name}.${name}`);
  const own = (name: string) => errors.filter((item) => item.field === name || item.field.startsWith(`${name}.`));
  const shown = Object.keys(schema.properties).filter((name) => !HIDDEN.has(name) && !(name === "function" && inline));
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
  const first = shown.filter((name) => required.has(name));
  const rest = shown.filter((name) => !required.has(name));
  const pool = textOf(node.value.pool, "default");
  const usual = TRAINING.has(node.type) ? "explicit" : "auto";
  return (
    <FieldGroup className="gap-5">
      <Description node={node} set={set("description")} disabled={disabled} />
      <Wiring node={node} errors={errors} disabled={disabled} />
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
          {inline ? "Use a function of the project instead" : "Write the code here instead"}
        </Button>
      )}
      <Accordion type="single" collapsible>
        <AccordionItem value="more" className="border-b-0">
          <AccordionTrigger className="py-2 text-muted-foreground">How it runs</AccordionTrigger>
          <AccordionContent>
            <FieldGroup className="gap-5 pt-2">
              <FieldRow
                id={`${node.name}-enabled`}
                label="Part of a build"
                hint="Off leaves it out of every build. What it wrote before stays, and what reads that goes on"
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
              <FieldRow label="Pool" hint="The workers that run this transform" errors={own("pool")}>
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
              <FieldRow label="Rebuild" errors={own("rebuild")}>
                <Choice
                  value={textOf(node.value.rebuild ?? usual)}
                  options={[
                    { value: "auto", label: "Whenever what it writes is stale" },
                    { value: "explicit", label: "Only on request" },
                  ]}
                  onChange={(next) => set("rebuild")(next === usual ? undefined : next)}
                  disabled={disabled}
                />
              </FieldRow>
              <div className="grid grid-cols-2 gap-4">
                <FieldRow label="Timeout" errors={own("timeout")}>
                  <TextInput
                    value={textOf(node.value.timeout)}
                    onCommit={(next) => set("timeout")(next || undefined)}
                    placeholder="30m"
                    disabled={disabled}
                  />
                </FieldRow>
                <FieldRow label="Extra attempts" errors={own("retries")}>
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
const PLACE = ["connection", "path", "table", "query", "format", "options", "refresh", "mode", "keys"];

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
  const database = node.value.table !== undefined || node.value.query !== undefined;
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
  const stored = node.value.stored ?? (written || database);
  return (
    <FieldGroup className="gap-5">
      <Description node={node} set={set("description")} disabled={disabled} />
      <FieldRow
        label="Where it lives"
        hint={
          written
            ? `${node.writer?.name} writes it. In a connection it is written there once its checks have passed`
            : "No transform writes it, so it is read from a connection, or its rows stand in the flow"
        }
        errors={own("")}
      >
        <Choice
          value={node.typed ? "flow" : node.external ? "connection" : "store"}
          options={[
            ...(written ? [{ value: "store", label: "In the store, as a snapshot" }] : []),
            { value: "connection", label: "In a connection" },
            ...(written ? [] : [{ value: "flow", label: "In the flow, typed in" }]),
          ]}
          onChange={(next) =>
            edit((files) => {
              const away = [...PLACE, "values"].reduce(
                (result, name) => nodeSet(result, node.name, [name], undefined),
                files,
              );
              if (next === "store") return away;
              if (next === "flow")
                return nodeSet(away, node.name, ["values"], { types: { column_1: "String" }, rows: [] });
              return nodeSet(nodeSet(away, node.name, ["connection"], "project"), node.name, ["path"], "");
            })
          }
          disabled={disabled}
        />
      </FieldRow>
      {node.typed && (
        <FieldRow label="Rows" errors={own("values")}>
          <TableEditor
            className="max-h-96"
            table={tableOf(node.value.values)}
            onChange={(table) => set("values")(tableWrite(table))}
            disabled={disabled}
          />
        </FieldRow>
      )}
      {node.external && (
        <>
          {control("connection", "Connection", true)}
          {database ? control("table", "Table", !node.value.query) : control("path", "Path", true)}
          {database && !written && node.value.query !== undefined && control("query")}
          {!disabled && (
            <Button
              type="button"
              variant="link"
              size="sm"
              className="h-auto justify-start p-0 text-muted-foreground"
              onClick={() =>
                edit((files) => {
                  const away = database ? ["table", "query", "refresh"] : ["path", "format"];
                  const cleared = away.reduce((result, name) => nodeSet(result, node.name, [name], undefined), files);
                  return nodeSet(cleared, node.name, [database ? "path" : "table"], "");
                })
              }
            >
              {database ? "Use a file instead" : "Use a database table instead"}
            </Button>
          )}
          {!database && control("format")}
          {written ? control("mode", "When it is written") : database && control("refresh", "Read again")}
          {written && node.value.mode === "merge" && control("keys", "Key columns", true)}
          {control("options")}
        </>
      )}
      {(!written || (LAZY.has(node.type) && !node.external)) && (
        <FieldRow
          label="Keep a snapshot"
          hint={written ? "Off keeps no rows: what reads it reads through it" : "Off reads it where it is, each time"}
          errors={own("stored")}
        >
          <Switch
            checked={Boolean(stored)}
            onCheckedChange={(on) => set("stored")(on === (written || database) ? undefined : on)}
            disabled={disabled ?? false}
          />
        </FieldRow>
      )}
      <Group node={node} set={set("group")} errors={own("group")} disabled={disabled} />
    </FieldGroup>
  );
}
