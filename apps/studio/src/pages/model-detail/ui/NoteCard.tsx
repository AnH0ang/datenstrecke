import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { PencilIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { errorText, modelGetQueryKey, modelNoteSetMutation, type Version } from "@/shared/api";
import { Form, useAppForm } from "@/shared/form";
import { ActionButton } from "@/shared/kit";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { FieldGroup } from "@datenstrecke/ui/components/field";

/** What people wrote about a version, such as why it was kept. */
export function NoteCard({ node, version }: { node: string; version: Version }) {
  const { project, query, allowed } = useEnvironment();
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const save = useMutation({
    ...modelNoteSetMutation(),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: modelGetQueryKey({ path: { project, node }, query }) });
      setEditing(false);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: { text: version.note, tags: version.tags.join(", ") },
    onSubmit: ({ value }) =>
      save.mutate({
        path: { project, node, fingerprint: version.snapshot.fingerprint },
        body: {
          text: value.text,
          tags: value.tags
            .split(",")
            .map((tag) => tag.trim())
            .filter(Boolean),
        },
      }),
  });
  const empty = !version.note && !version.tags.length;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Notes</Trans>
        </CardTitle>
        {!editing && (
          <CardAction>
            <ActionButton size="sm" variant="outline" blocked={allowed("model:write")} onClick={() => setEditing(true)}>
              <PencilIcon /> {empty ? t`Add` : t`Edit`}
            </ActionButton>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="px-5">
        {editing ? (
          <Form form={form}>
            <FieldGroup className="gap-4">
              <form.AppField name="text">
                {(field) => (
                  <field.TextAreaField id="note-text" label={t`Note`} rows={4} maxLength={10_000} autoFocus />
                )}
              </form.AppField>
              <form.AppField name="tags">
                {(field) => (
                  <field.TextField
                    id="note-tags"
                    label={t`Tags`}
                    description={t`Separated by commas`}
                    placeholder={t`candidate, spring campaign`}
                  />
                )}
              </form.AppField>
              <div className="flex justify-end gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => setEditing(false)}>
                  <Trans>Cancel</Trans>
                </Button>
                <Button type="submit" size="sm" disabled={save.isPending}>
                  <Trans>Save</Trans>
                </Button>
              </div>
            </FieldGroup>
          </Form>
        ) : empty ? (
          <p className="text-sm text-muted-foreground">
            <Trans>
              Nothing yet. Say what is special about this version, so that others know when they compare it.
            </Trans>
          </p>
        ) : (
          <div className="space-y-3">
            {version.note && <p className="text-sm wrap-break-word whitespace-pre-wrap">{version.note}</p>}
            <div className="flex flex-wrap gap-1">
              {version.tags.map((tag) => (
                <Badge key={tag} variant="secondary" className="font-normal">
                  {tag}
                </Badge>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
