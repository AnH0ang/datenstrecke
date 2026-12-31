import { t } from "@lingui/core/macro";
import { useMutation, useQuery } from "@tanstack/react-query";
import { SendIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { type FlowNode, nodeSet, useFlowDocument, type Value } from "@/entities/flow";
import { connectionListOptions, type Diagnostic, errorText, requestTryMutation } from "@/shared/api";
import { ActionButton, Combobox } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { FieldError } from "@datenstrecke/ui/components/field";
import { Switch } from "@datenstrecke/ui/components/switch";

import { requestWithoutBody } from "../model/body";
import { paramParse } from "../model/place";
import { type Definitions, resolved } from "../model/schema";
import { BodyInput } from "./BodyInput";
import { FieldRow } from "./FieldRow";
import { Choice, Rows, TextInput, toMapping, valueShow } from "./inputs";
import { RequestAnswer } from "./RequestAnswer";

const NO_PAGES = "-";
/** How each way to the next page reads. One that is not named here shows its own name. */
const WAYS: Record<string, string> = {
  number: t`By the number of the page`,
  offset: t`By the number of rows to skip`,
  cursor: t`By a mark or an address in the answer`,
  link: t`By the header Link`,
};
/** What a new one starts with, where the engine has no default. */
const FRESH: Record<string, Value> = { cursor: { cursor: "" } };
const PAGE_LABELS: Record<string, string> = {
  param: t`Parameter`,
  start: t`First page`,
  cursor: t`Where the mark is`,
  limit: t`Pages at most`,
  sent_in: t`Sent in`,
};
const SENT_IN: Record<string, string> = { address: t`The address`, body: t`The body` };

type Props = {
  node: FlowNode;
  errors: Diagnostic[];
  definitions: Definitions;
  disabled?: boolean | undefined;
};

/**
 * What to ask a web service for. The fields stand in the order in which a person finds them out: the address,
 * one try to see the answer, and then where the rows are in it and how it goes on.
 */
export function RequestField({ node, errors, definitions, disabled }: Props) {
  const { project, path, query, allowed } = useEnvironment();
  const edit = useFlowDocument((state) => state.edit);
  const { data: connections } = useQuery(connectionListOptions({ path }));
  const tried = useMutation(requestTryMutation());
  const request = (node.value.request ?? {}) as Value;
  const pages = (request.pages ?? undefined) as Value | undefined;
  const ways = (resolved(definitions.Request?.properties?.pages ?? {}, definitions).oneOf ?? []).map((item) =>
    resolved(item, definitions),
  );
  const way = ways.find((item) => item.properties?.type?.const === pages?.type);
  const name = textOf(node.value.connection);
  const binding = connections?.connections
    .find((item) => item.name === name)
    ?.bindings.find((item) => item.kind === (query.env === "prod" ? "prod" : "dev"));
  const id = (field: string) => `${node.name}-request-${field}`;
  const set = (field: string[], value: unknown) =>
    edit((files) => nodeSet(files, node.name, ["request", ...field], value), `${node.name}.request.${field.join(".")}`);
  const posts = request.method === "POST";
  const methodSet = (method: string) =>
    method === "POST" ? set(["method"], method) : set([], requestWithoutBody(request));
  const own = (field: string) =>
    errors.filter((item) => item.field === `request.${field}` || item.field.startsWith(`request.${field}.`));
  const send = () =>
    tried.mutate({
      path: { project, name },
      query,
      body: { request, format: textOf(node.value.format) || null, options: (node.value.options ?? {}) as Value },
    });
  return (
    <>
      <FieldRow
        id={id("path")}
        label={t`Address`}
        hint={
          binding
            ? t`What comes after ${textOf(binding.config.url)}/`
            : t`What comes after the address of the connection`
        }
        errors={[...errors.filter((item) => item.field === "request"), ...own("path")]}
      >
        <TextInput
          id={id("path")}
          value={textOf(request.path)}
          onCommit={(next) => set(["path"], next)}
          placeholder="orders"
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow
        id={id("method")}
        label={t`Method`}
        hint={posts ? undefined : t`Most services answer to GET. A search or GraphQL often wants a POST`}
        errors={own("method")}
      >
        <Choice
          id={id("method")}
          value={posts ? "POST" : "GET"}
          options={[
            { value: "GET", label: "GET" },
            { value: "POST", label: t`POST, with a body` },
          ]}
          onChange={methodSet}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow
        label={t`Parameters`}
        hint={t`What stands behind the ? in the address, such as ${"since: ${run.date}"}`}
        errors={own("params")}
      >
        <Rows
          entries={Object.entries((request.params ?? {}) as Value)}
          onChange={(next) => set(["params"], next.length ? toMapping(next) : undefined)}
          add={t`Add a parameter`}
          fresh={() => ["", ""]}
          disabled={disabled}
          row={([key, value], update) => (
            <>
              <TextInput
                value={key}
                onCommit={(next) => update([next, value])}
                placeholder={t`Name`}
                aria-label={t`Name of the parameter`}
                disabled={disabled}
              />
              <TextInput
                value={valueShow(value)}
                onCommit={(next) => update([key, paramParse(next)])}
                placeholder={t`Value`}
                aria-label={key ? t`Value of ${key}` : t`Value of the parameter`}
                disabled={disabled}
              />
            </>
          )}
        />
      </FieldRow>
      {posts && (
        <>
          <FieldRow
            id={id("body")}
            label={t`Body`}
            hint={t`As YAML or JSON. A text can use ${"${params.NAME}"} and ${"${run.date}"}`}
            errors={own("body")}
          >
            <BodyInput
              id={id("body")}
              value={request.body as Value | undefined}
              onCommit={(next) => set(["body"], next)}
              disabled={disabled}
            />
          </FieldRow>
          <FieldRow id={id("encoding")} label={t`Sent as`} errors={own("encoding")}>
            <Choice
              id={id("encoding")}
              value={textOf(request.encoding, "json")}
              options={[
                { value: "json", label: "JSON" },
                { value: "form", label: t`A form, as a web page sends it` },
              ]}
              onChange={(next) => set(["encoding"], next === "json" ? undefined : next)}
              disabled={disabled}
            />
          </FieldRow>
          <FieldRow
            id={id("read_only")}
            label={t`It only reads`}
            hint={
              request.read_only
                ? t`A build sends it again after an error`
                : t`Off: a build sends it once, because it could change something in the service`
            }
            errors={own("read_only")}
          >
            <Switch
              id={id("read_only")}
              checked={Boolean(request.read_only)}
              onCheckedChange={(next) => set(["read_only"], next || undefined)}
              disabled={disabled ?? false}
            />
          </FieldRow>
        </>
      )}
      <div className="space-y-3">
        <ActionButton
          type="button"
          variant="outline"
          size="sm"
          blocked={
            allowed("dataset:preview") ?? (posts ? (allowed("flow:run") ?? allowed("connection:use")) : undefined)
          }
          disabled={!name || tried.isPending}
          onClick={send}
        >
          <SendIcon /> {tried.isPending ? t`Waiting for the answer…` : t`Try it`}
        </ActionButton>
        {!tried.data && !tried.isError && (
          <p className="text-sm text-muted-foreground">
            {posts
              ? t`Sends the POST once, for real, and shows what comes back. Previews and checks never send it.`
              : t`Sends one request and shows what comes back. Nothing is stored.`}
          </p>
        )}
        {tried.isError && <FieldError>{errorText(tried.error)}</FieldError>}
        {tried.data && (
          <RequestAnswer
            answer={tried.data}
            rows={textOf(request.rows)}
            paged={pages !== undefined}
            onRows={disabled ? undefined : (next) => set(["rows"], next || undefined)}
          />
        )}
      </div>
      <FieldRow
        id={id("rows")}
        label={t`Where the rows are`}
        hint={t`In JSON, such as data.items. Empty takes the whole answer`}
        errors={own("rows")}
      >
        <Combobox
          free
          id={id("rows")}
          value={textOf(request.rows)}
          onChange={(next) => set(["rows"], next || undefined)}
          options={(tried.data?.lists ?? [])
            .filter((item) => item.path)
            .map((item) => ({ value: item.path, hint: t`${count(item.rows)} rows` }))}
          placeholder={t`The whole answer`}
          disabled={disabled}
        />
      </FieldRow>
      <FieldRow
        id={id("pages")}
        label={t`Next page`}
        hint={way?.description ?? t`For a service that hands out its rows in parts`}
        errors={errors.filter((item) => item.field === "request.pages")}
      >
        <Choice
          id={id("pages")}
          value={textOf(pages?.type) || NO_PAGES}
          options={[
            { value: NO_PAGES, label: t`One answer holds everything` },
            ...ways.map((item) => {
              const type = textOf(item.properties?.type?.const);
              return { value: type, label: WAYS[type] ?? type };
            }),
          ]}
          onChange={(next) => set(["pages"], next === NO_PAGES ? undefined : { type: next, ...FRESH[next] })}
          disabled={disabled}
        />
      </FieldRow>
      {way && (
        <div className="grid grid-cols-2 gap-4">
          {Object.entries(way.properties ?? {})
            .filter(([field]) => field !== "type" && (field !== "sent_in" || posts))
            // Every way has a limit, and hardly anybody needs to change it.
            .toSorted(([a], [b]) => Number(a === "limit") - Number(b === "limit"))
            .map(([field, schema]) => (
              <FieldRow
                key={field}
                id={id(`pages-${field}`)}
                label={PAGE_LABELS[field] ?? field}
                hint={schema.description}
                required={way.required?.includes(field) ?? false}
                errors={own(`pages.${field}`)}
              >
                {schema.enum ? (
                  <Choice
                    id={id(`pages-${field}`)}
                    value={textOf(pages?.[field] ?? schema.default)}
                    options={schema.enum.map((item) => ({ value: item, label: SENT_IN[item] ?? item }))}
                    onChange={(next) => set(["pages", field], next === schema.default ? undefined : next)}
                    disabled={disabled}
                  />
                ) : (
                  <TextInput
                    id={id(`pages-${field}`)}
                    type={schema.type === "integer" ? "number" : "text"}
                    value={valueShow(pages?.[field])}
                    placeholder={valueShow(schema.default)}
                    onCommit={(next) =>
                      set(
                        ["pages", field],
                        next === "" && schema.default !== undefined
                          ? undefined
                          : schema.type === "integer"
                            ? Number(next)
                            : next,
                      )
                    }
                    disabled={disabled}
                  />
                )}
              </FieldRow>
            ))}
        </div>
      )}
    </>
  );
}
