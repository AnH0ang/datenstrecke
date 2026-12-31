import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { errorText, type LanguageModel, languageModelSetMutation } from "@/shared/api";
import { type Check, every, Form, key, required, url, useAppForm, useStore } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@datenstrecke/ui/components/field";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@datenstrecke/ui/components/select";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { Switch } from "@datenstrecke/ui/components/switch";

/** The kinds that a project can connect. Only an installation provides others, by their names. */
export type Type = Exclude<LanguageModel["type"], "named">;
export const TYPES: Record<Type, { label: string; home: string; model: string }> = {
  openai: { label: t`OpenAI-compatible`, home: "https://api.openai.com/v1", model: t`The name that the server uses` },
  anthropic: { label: "Anthropic", home: "https://api.anthropic.com", model: t`Such as claude-opus-5-6` },
};

type Values = {
  name: string;
  type: Type;
  model: string;
  base_url: string;
  api_key: string;
  /** One header per line, as `Name: value`. */
  headers: string;
  sees_rows: boolean;
};
export type ModelDraft = Values & { known: boolean; secrets: string[] };

export const NEW_MODEL: ModelDraft = {
  known: false,
  secrets: [],
  name: "",
  type: "openai",
  model: "",
  base_url: "https://api.openai.com/v1",
  api_key: "",
  headers: "",
  sees_rows: false,
};

const linesOf = (text: string) => text.split("\n").filter((line) => line.trim());
const headersOf = (text: string) =>
  Object.fromEntries(
    linesOf(text).map((line) => [line.slice(0, line.indexOf(":")).trim(), line.slice(line.indexOf(":") + 1).trim()]),
  );
const headerLines: Check = ({ value }) =>
  linesOf(value).every((line) => /^\s*[\w-]+\s*:\s*\S/.test(line)) ? undefined : t`Write each header as Name: value`;

/** Connects a language model or changes one. */
export function LanguageModelForm({
  draft: { known, secrets, ...values },
  onClose,
  onSaved,
}: {
  draft: ModelDraft;
  onClose: () => void;
  onSaved: (name: string) => void;
}) {
  const { path } = useEnvironment();
  const save = useMutation({ ...languageModelSetMutation(), onSuccess: ({ name }) => onSaved(name) });
  const form = useAppForm({
    defaultValues: values,
    onSubmit: ({ value: { name, headers, ...rest } }) =>
      save.mutate({ path: { ...path, name }, body: { ...rest, headers: headersOf(headers) } }),
  });
  const { type, base_url: address } = useStore(form.store, (state) => state.values);
  // The server drops the secrets then, so that nobody can have them sent somewhere else.
  const kept = address === values.base_url && type === values.type ? secrets : [];
  const secretHint = (name: string) => (kept.includes(name) ? t`•••••••• set, leave empty to keep it` : "");
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{known ? t`Edit ${values.name}` : t`Connect a model`}</SheetTitle>
        <SheetDescription>
          <Trans>
            Whoever may use the assistant in this project uses this model, with this key. It has to be able to call
            tools.
          </Trans>
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.Field name="type">
          {(field) => (
            <Field>
              <FieldLabel htmlFor="model-type">
                <Trans>Type</Trans>
              </FieldLabel>
              <Select
                value={field.state.value}
                onValueChange={(next) => {
                  // The address of the other type is of no use.
                  if (form.getFieldValue("base_url") === TYPES[field.state.value].home || !address)
                    form.setFieldValue("base_url", TYPES[next as Type].home);
                  field.handleChange(next as Type);
                }}
              >
                <SelectTrigger id="model-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(TYPES).map(([name, { label }]) => (
                    <SelectItem key={name} value={name}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <FieldDescription>
                {type === "openai"
                  ? t`OpenAI, Azure, OpenRouter, Ollama, vLLM and everything else with the Chat Completions API of OpenAI.`
                  : t`The API of Anthropic, for Claude.`}
              </FieldDescription>
            </Field>
          )}
        </form.Field>
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField id="model-name" label={t`Name`} disabled={known} className="font-mono" placeholder="gpt" />
          )}
        </form.AppField>
        <form.AppField name="base_url" validators={{ onSubmit: every(required, url) }}>
          {(field) => (
            <field.TextField
              id="model-address"
              label={t`Address`}
              className="font-mono"
              placeholder={TYPES[type].home}
              description={t`The server of datenstrecke has to reach it. For Ollama, that is http://<host>:11434/v1.`}
            />
          )}
        </form.AppField>
        <form.AppField name="model" validators={{ onSubmit: required }}>
          {(field) => (
            <field.TextField id="model-model" label={t`Model`} className="font-mono" description={TYPES[type].model} />
          )}
        </form.AppField>
        <form.AppField name="api_key">
          {(field) => (
            <field.TextField
              id="model-key"
              label={t`API key`}
              type="password"
              autoComplete="off"
              placeholder={secretHint("api_key")}
              description={t`Written once and never shown. A server of your own may need none.`}
            />
          )}
        </form.AppField>
        <form.AppField name="headers" validators={{ onSubmit: headerLines }}>
          {(field) => (
            <field.TextAreaField
              id="model-headers"
              label={t`Headers`}
              rows={2}
              className="font-mono text-xs"
              placeholder={secretHint("headers")}
              description={t`For a gateway that wants more than the key, one per line, such as X-Team: data.`}
            />
          )}
        </form.AppField>
        <form.Field name="sees_rows">
          {(field) => (
            <Field orientation="horizontal">
              <FieldContent>
                <FieldLabel htmlFor="model-rows">
                  <Trans>It may see rows</Trans>
                </FieldLabel>
                <FieldDescription>
                  <Trans>
                    Rows, and values such as the smallest and the largest one, can then be sent to this address. Without
                    it, the assistant works from names, types and counts.
                  </Trans>
                </FieldDescription>
              </FieldContent>
              <Switch id="model-rows" checked={field.state.value} onCheckedChange={field.handleChange} />
            </Field>
          )}
        </form.Field>
        {save.isError && <FieldError>{errorText(save.error)}</FieldError>}
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={save.isPending}>
          <Trans>Save and test</Trans>
        </Button>
      </SheetFooter>
    </Form>
  );
}
