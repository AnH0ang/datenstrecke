import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FolderIcon, FolderOpenIcon, PlusIcon, Table2Icon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { fileParse, type FlowNode, MANIFEST, nodeSet, useFlowDocument, type Value } from "@/entities/flow";
import {
  connectionBrowseOptions,
  connectionListOptions,
  type Diagnostic,
  errorText,
  poolListOptions,
  stepListOptions,
} from "@/shared/api";
import { Combobox, EmptyState } from "@/shared/kit";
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
import { FieldRow } from "./FieldRow";
import {
  Choice,
  ColumnSelect,
  ColumnsSelect,
  NodeSelect,
  Rows,
  TextInput,
  toMapping,
  valueParse,
  valueShow,
} from "./inputs";
import { textOf } from "@/shared/lib/text";

/** Fields that every node accepts. They come last and folded, because defaults are right for most nodes. */
const COMMON = ["group", "materialize", "rebuild", "pool", "timeout", "retries"];
const HIDDEN = new Set(["type", "description", "columns", "checks", "ops", ...COMMON]);
const MULTILINE = new Set(["query"]);

const LABELS: Record<string, string> = {
  by: "Key columns",
  into: "Parts",
  keys: "Key columns",
  tune: "Hyperparameter search",
  rebuild: "Rebuild",
  materialize: "Store a snapshot",
};
const labelOf = (name: string) => LABELS[name] ?? (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll("_", " ");
const list = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** Names that an expression may use as ${…}. */
export function useVariables(): string[] {
  const manifest = useFlowDocument((state) => state.files[MANIFEST] ?? "");
  const params = (fileParse(manifest).value.params ?? {}) as Value;
  return ["run.date", ...Object.keys(params).map((name) => `params.${name}`)];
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
          {error && <p className="p-2 text-sm text-destructive">{errorText(error)}</p>}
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
  const { path, project, branch } = useEnvironment();
  const { data } = useQuery(stepListOptions({ path, query: { ref: branch } }));
  const step = data?.steps.find((item) => item.function === value);
  return (
    <>
      <Combobox
        free
        id={id}
        value={textOf(value)}
        onChange={set}
        options={(data?.steps ?? []).map((item) => ({ value: item.function, hint: item.description }))}
        placeholder="steps.features:my_function"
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
            className="underline underline-offset-4 hover:text-primary"
          >
            Open {step.file}
          </Link>
          {Object.keys(step.inputs).length > 0 && ` · reads ${Object.keys(step.inputs).join(", ")}`}
        </p>
      )}
      {data?.steps.length === 0 && node.type === "python" && (
        <p className="text-sm text-muted-foreground">Add a function with type hints to the steps folder first.</p>
      )}
    </>
  );
}

function InputsField({ node, value, set, disabled }: FieldProps) {
  return (
    <Rows
      entries={Object.entries((value ?? {}) as Record<string, string>)}
      onChange={(entries) => set(toMapping(entries))}
      add="Add an input"
      fresh={() => [node.type === "sql" ? "t" : "input", ""]}
      disabled={disabled}
      row={([local, reference], update) => (
        <>
          <TextInput
            value={local}
            onCommit={(next) => update([next, reference])}
            className="w-32 shrink-0"
            aria-label="Name inside the node"
            disabled={disabled}
          />
          <NodeSelect
            value={reference}
            onChange={(next) => update([local, next])}
            except={node.name}
            disabled={disabled}
          />
        </>
      )}
    />
  );
}

/** Values of a mapping: Polars options, estimator parameters, or the settings of a step. */
function MappingField({ node, name, value, set, disabled }: FieldProps) {
  const { path, branch } = useEnvironment();
  const { data } = useQuery({ ...stepListOptions({ path, query: { ref: branch } }), enabled: node.type === "python" });
  const step = data?.steps.find((item) => item.function === node.value.function);
  const entries = Object.entries((value ?? {}) as Value);
  const known =
    name !== "params"
      ? []
      : node.type === "train"
        ? (ESTIMATORS.find((item) => item.value === node.value.estimator)?.params ?? [])
        : (step?.params.map((item) => item.name) ?? []);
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

function PartsField({ value, set, disabled }: FieldProps) {
  const entries = Object.entries((value ?? {}) as Record<string, number>);
  return (
    <Rows
      entries={entries}
      onChange={(next) => set(toMapping(next))}
      add="Add a part"
      fresh={() => [`part_${entries.length + 1}`, 0]}
      disabled={disabled}
      row={([part, fraction], update) => (
        <>
          <TextInput
            value={part}
            onCommit={(next) => update([next, fraction])}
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

function ValidationField({ value, set, disabled }: FieldProps) {
  const inner = (value ?? { holdout: 0.2 }) as Value;
  const kind = Object.keys(inner)[0] ?? "holdout";
  const start: Value = { holdout: 0.2, folds: 5, input: "" };
  return (
    <div className="flex gap-2">
      <Choice
        value={kind}
        options={[
          { value: "holdout", label: "Hold out a share" },
          { value: "folds", label: "Cross-validate" },
          { value: "input", label: "Another dataset" },
        ]}
        onChange={(next) => set({ [next]: start[next] })}
        disabled={disabled}
      />
      {kind === "input" ? (
        <NodeSelect
          value={textOf(inner.input)}
          onChange={(next) => set({ input: next })}
          kind="dataset"
          disabled={disabled}
        />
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

function TuneField({ value, set, disabled }: FieldProps) {
  const inner = value as Value | undefined;
  const space = (inner?.space ?? {}) as Record<string, Value>;
  if (!inner) {
    return (
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={disabled}
        onClick={() => set({ trials: 20, space: { max_depth: { int: [2, 10] } } })}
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

/** Controls that know more than the schema says. Everything else follows from the type of the field. */
const SPECIAL: Record<string, (props: FieldProps) => ReactNode> = {
  connection: (props) => <ConnectionField {...props} />,
  path: (props) => <PathField {...props} />,
  function: (props) => <FunctionField {...props} />,
  inputs: (props) => <InputsField {...props} />,
  into: (props) => <PartsField {...props} />,
  validation: (props) => <ValidationField {...props} />,
  tune: (props) => <TuneField {...props} />,
  input: ({ node, value, set, disabled, invalid, id }) => (
    <NodeSelect
      id={id}
      value={textOf(value)}
      onChange={set}
      kind="dataset"
      except={node.name}
      disabled={disabled}
      invalid={invalid}
    />
  ),
  model: ({ node, value, set, disabled, invalid, id }) => (
    <NodeSelect
      id={id}
      value={textOf(value)}
      onChange={set}
      kind="model"
      except={node.name}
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
  focus?: boolean;
  children?: ReactNode;
};

/** The form of a node, generated from the JSON Schema of its type. `children` stand after its own fields. */
export function NodeForm({ node, errors, disabled, children }: Props) {
  const { data: root, isPending } = useFlowSchema();
  const { data: pools } = useQuery(poolListOptions());
  const columnsOf = useColumnsOf();
  const edit = useFlowDocument((state) => state.edit);
  const definitions = root?.$defs ?? {};
  const schema = nodeSchema(node.type, definitions);
  if (isPending) return <Skeleton className="h-64" />;
  if (!schema?.properties)
    return (
      <EmptyState icon={Table2Icon} title="Unknown node type">
        Set `type` in the YAML.
      </EmptyState>
    );

  const columns = columnsOf(node.value.input);
  const required = new Set([
    ...(schema.required ?? []),
    ...(node.type === "sink" || node.type === "source" ? ["path"] : []),
  ]);
  const set = (name: string) => (value: unknown) =>
    edit((files) => nodeSet(files, node.name, [name], value), `${node.name}.${name}`);
  const own = (name: string) => errors.filter((item) => item.field === name || item.field.startsWith(`${name}.`));
  const database = node.value.table !== undefined || node.value.query !== undefined;

  const names = Object.keys(schema.properties).filter((name) => !HIDDEN.has(name));
  const shown = names.filter((name) => {
    if (node.type !== "source" && node.type !== "sink") return true;
    // A file and a table are two ways to say where. Only the one in use is on the form.
    if (["table", "query", "refresh"].includes(name))
      return database || (name === "query" && node.value.query !== undefined);
    return !(["path", "format"].includes(name) && database);
  });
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
  return (
    <FieldGroup className="gap-5">
      <FieldRow id={`${node.name}-description`} label="Description">
        <TextInput
          id={`${node.name}-description`}
          value={textOf(node.value.description)}
          onCommit={(next) => set("description")(next || undefined)}
          placeholder="What this node is for"
          className="font-sans text-sm md:text-sm"
          disabled={disabled}
        />
      </FieldRow>
      {first.map(field)}
      {(node.type === "source" || node.type === "sink") && !disabled && (
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto justify-start p-0 text-muted-foreground"
          onClick={() =>
            edit((files) => {
              const away = database ? ["table", "query"] : ["path", "format"];
              const cleared = away.reduce((result, name) => nodeSet(result, node.name, [name], undefined), files);
              return nodeSet(cleared, node.name, [database ? "path" : "table"], "");
            })
          }
        >
          {database ? "Use a file instead" : "Use a database table instead"}
        </Button>
      )}
      {children}
      {rest.map(field)}
      <Accordion type="single" collapsible>
        <AccordionItem value="more" className="border-b-0">
          <AccordionTrigger className="py-2 text-muted-foreground">How it runs</AccordionTrigger>
          <AccordionContent>
            <FieldGroup className="gap-5 pt-2">
              <FieldRow
                id={`${node.name}-group`}
                label="Group"
                hint="Draws a frame around the nodes that share it"
                errors={own("group")}
              >
                <TextInput
                  id={`${node.name}-group`}
                  value={textOf(node.value.group)}
                  onCommit={(next) => set("group")(next || undefined)}
                  disabled={disabled}
                />
              </FieldRow>
              <FieldRow label="Pool" hint="The workers that run this node" errors={own("pool")}>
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
              <FieldRow
                label="Store a snapshot"
                hint="Off inlines the node into its consumers"
                errors={own("materialize")}
              >
                <Switch
                  checked={
                    node.value.materialize !== false &&
                    !(node.type === "source" && !database && node.value.materialize !== true)
                  }
                  onCheckedChange={(on) =>
                    set("materialize")(node.type === "source" ? on || undefined : on ? undefined : false)
                  }
                  disabled={disabled ?? false}
                />
              </FieldRow>
              <FieldRow label="Rebuild" errors={own("rebuild")}>
                <Choice
                  value={textOf(node.value.rebuild ?? (node.type === "train" ? "explicit" : "auto"))}
                  options={[
                    { value: "auto", label: "Whenever it is stale" },
                    { value: "explicit", label: "Only on request" },
                  ]}
                  onChange={(next) =>
                    set("rebuild")(next === (node.type === "train" ? "explicit" : "auto") ? undefined : next)
                  }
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
