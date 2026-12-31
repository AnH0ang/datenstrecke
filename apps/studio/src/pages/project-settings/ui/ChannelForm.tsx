import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { useEnvironment } from "@/entities/environment";
import { channelListOptions, channelSetMutation, errorText } from "@/shared/api";
import { email, every, Form, key, required, url, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import { FieldError, FieldGroup } from "@datenstrecke/ui/components/field";
import { SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@datenstrecke/ui/components/sheet";

import { CHANNEL_KINDS, type ChannelKind } from "../model/channel-kinds";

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
        <SheetTitle>{known ? t`Edit ${channel.name}` : t`Add a channel`}</SheetTitle>
        <SheetDescription>
          <Trans>Stored on the server. The rules of the manifest refer to it by name.</Trans>
        </SheetDescription>
      </SheetHeader>
      <FieldGroup className="min-h-0 flex-1 overflow-auto p-5">
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField
              id="channel-name"
              label={t`Name`}
              disabled={known}
              className="font-mono"
              placeholder="ml-alerts"
            />
          )}
        </form.AppField>
        <form.AppField name="kind">
          {(field) => (
            <field.SelectField
              id="channel-kind"
              label={t`Kind`}
              options={Object.entries(CHANNEL_KINDS).map(([value, { label, icon: Icon }]) => ({
                value,
                label: (
                  <>
                    <Icon /> {label}
                  </>
                ),
              }))}
            />
          )}
        </form.AppField>
        <form.Subscribe selector={(state) => state.values.kind}>
          {(kind) =>
            kind === "email" ? (
              <form.AppField name="target" validators={{ onSubmit: every(required, email) }}>
                {(field) => <field.TextField id="channel-target" label={t`Address`} type="email" />}
              </form.AppField>
            ) : (
              <form.AppField name="url" validators={{ onSubmit: known ? url : every(required, url) }}>
                {(field) => (
                  <field.TextField
                    id="channel-url"
                    label={t`Webhook address`}
                    description={[
                      CHANNEL_KINDS[kind].help,
                      t`Whoever has it can post, so it is stored encrypted and only its host is shown.`,
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    type="url"
                    autoComplete="off"
                    placeholder={known ? t`Unchanged` : CHANNEL_KINDS[kind].example}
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
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={save.isPending}>
          <Trans>Save</Trans>
        </Button>
      </SheetFooter>
    </Form>
  );
}
