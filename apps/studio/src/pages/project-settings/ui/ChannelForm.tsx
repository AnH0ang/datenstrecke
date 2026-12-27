import { Button } from "@datenstrecke/ui/components/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { channelListOptions, channelSetMutation, errorText } from "@/shared/api";
import { email, every, Form, key, required, url, useAppForm } from "@/shared/form";

export type ChannelKind = "slack" | "webhook" | "email";
export type ChannelDraft = { known: boolean; name: string; kind: ChannelKind; target: string; url: string };

/** Adds a channel or changes one. */
export function ChannelForm({ draft: { known, ...channel }, onClose }: { draft: ChannelDraft; onClose: () => void }) {
  const { path } = useEnvironment();
  const client = useQueryClient();
  const save = useMutation({
    ...channelSetMutation(),
    onSuccess: () => {
      onClose();
      void client.invalidateQueries({ queryKey: channelListOptions({ path }).queryKey });
    },
  });
  const form = useAppForm({
    defaultValues: channel,
    onSubmit: ({ value: { name, ...body } }) => save.mutate({ path: { ...path, name }, body }),
  });
  return (
    <Form form={form} className="flex h-full min-h-0 flex-col">
      <SheetHeader>
        <SheetTitle>{known ? `Edit ${channel.name}` : "Add a channel"}</SheetTitle>
        <SheetDescription>A webhook may also start something, such as a retraining when data drifts.</SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField
              id="channel-name"
              label="Name"
              disabled={known}
              className="font-mono"
              placeholder="ml-alerts"
            />
          )}
        </form.AppField>
        <form.Field name="kind">
          {(field) => (
            <Field>
              <FieldLabel>Kind</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                value={field.state.value}
                onValueChange={(kind) => kind && field.handleChange(kind as ChannelKind)}
              >
                <ToggleGroupItem value="slack">Slack</ToggleGroupItem>
                <ToggleGroupItem value="webhook">Webhook</ToggleGroupItem>
                <ToggleGroupItem value="email">E-mail</ToggleGroupItem>
              </ToggleGroup>
            </Field>
          )}
        </form.Field>
        <form.Subscribe selector={(state) => state.values.kind === "email"}>
          {(mail) =>
            mail ? (
              <form.AppField name="target" validators={{ onSubmit: every(required, email) }}>
                {(field) => <field.TextField id="channel-target" label="Address" type="email" />}
              </form.AppField>
            ) : (
              <form.AppField name="url" validators={{ onSubmit: known ? url : every(required, url) }}>
                {(field) => (
                  <field.TextField
                    id="channel-url"
                    label="Webhook address"
                    description="Whoever has it can post, so it is stored encrypted and only its host is shown."
                    type="url"
                    autoComplete="off"
                    placeholder={known ? "Unchanged" : "https://hooks.slack.com/services/…"}
                  />
                )}
              </form.AppField>
            )
          }
        </form.Subscribe>
        {save.isError && <FieldError>{errorText(save.error)}</FieldError>}
      </FieldGroup>
      <SheetFooter className="flex-row justify-end">
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={save.isPending}>
          Save
        </Button>
      </SheetFooter>
    </Form>
  );
}
