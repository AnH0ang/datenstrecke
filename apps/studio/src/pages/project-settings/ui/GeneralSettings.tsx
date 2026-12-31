import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { manifestSet, useFlowDocument } from "@/entities/flow";
import { useInstanceAllowed } from "@/entities/session";
import { useManifest } from "@/features/file-save";
import { ProjectCopy } from "@/features/project-copy";
import {
  errorText,
  projectDeleteMutation,
  projectGetOptions,
  projectListQueryKey,
  projectSyncMutation,
  projectUpdateMutation,
  readerListOptions,
} from "@/shared/api";
import { url, useAppForm, useStore, wholeNumber } from "@/shared/form";
import { ActionButton, Ago, Confirm, Loaded, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import { Input } from "@datenstrecke/ui/components/input";

import { ExportSection } from "./ExportSection";
import { Section } from "./Section";
import { listed } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";

export function GeneralSettings() {
  const { path, project, branch, locked, allowed } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const found = useQuery(projectGetOptions({ path }));
  const manifest = useManifest();
  const [deleting, setDeleting] = useState(false);
  const [copying, setCopying] = useState(false);
  const creatable = useInstanceAllowed();
  const refresh = () => client.invalidateQueries({ queryKey: projectGetOptions({ path }).queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const update = useMutation({
    ...projectUpdateMutation(),
    onSuccess: () => {
      toast.success(t`Saved`);
      void refresh();
    },
    onError: failed,
  });
  const sync = useMutation({
    ...projectSyncMutation(),
    onSuccess: (data) => {
      if (data.remote_error) toast.error(data.remote_error);
      else toast.success(t`All branches are pushed`);
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({
    ...projectDeleteMutation(),
    onSuccess: async () => {
      useFlowDocument.getState().discard();
      await navigate({ to: "/" });
      await client.invalidateQueries({ queryKey: projectListQueryKey() });
      toast.success(t`${project} is deleted`);
    },
    onError: failed,
  });
  /** The other projects that lose something. */
  const { data: read } = useQuery({ ...readerListOptions({ path }), enabled: !allowed("flow:read") });
  const readers = [...new Set(read?.readers.map((reader) => reader.project))];
  const lost = [...new Set(read?.readers.map((reader) => reader.dataset))].join(", ");
  const written = textOf(manifest.value.description);
  const about = useAppForm({
    defaultValues: { text: written },
    onSubmit: ({ value }) =>
      manifest.change("Change the description", (files) => manifestSet(files, ["description"], value.text)),
  });
  const remote = useAppForm({
    defaultValues: { url: found.data?.remote_url ?? "", token: "" },
    onSubmit: ({ value }) =>
      update.mutate({
        path,
        body: { remote_url: value.url, ...(value.token ? { remote_token: value.token } : {}) },
      }),
  });
  const keep = useAppForm({
    defaultValues: {
      snapshots: String(found.data?.keep_snapshots ?? 5),
      days: String(found.data?.keep_days ?? 7),
    },
    onSubmit: ({ value }) =>
      update.mutate({ path, body: { keep_snapshots: Number(value.snapshots), keep_days: Number(value.days) } }),
  });
  const twin = useAppForm({ defaultValues: {}, onSubmit: () => setCopying(true) });
  const goodbye = useAppForm({ defaultValues: { typed: "" }, onSubmit: () => setDeleting(true) });
  const same = {
    about: useStore(about.store, (state) => state.isDefaultValue),
    remote: useStore(remote.store, (state) => state.isDefaultValue),
    keep: useStore(keep.store, (state) => state.isDefaultValue),
  };
  const confirmed = useStore(goodbye.store, (state) => state.values.typed === project);
  // What is stored now replaces what was typed, also after a save.
  useEffect(() => about.reset(), [about, written]);
  useEffect(() => {
    remote.reset();
    keep.reset();
  }, [remote, keep, found.data]);
  const blocked = allowed("project:update");
  return (
    <Page>
      <PageHeader
        title={t`General`}
        description={t`What the project is, where it is mirrored, and how long it keeps data.`}
      />
      <Loaded query={found}>
        {(data) => (
          <>
            <Section
              title={t`Description`}
              description={
                <Trans>
                  The key of the project is <Name>{data.slug}</Name>. It is part of every address and cannot change.
                </Trans>
              }
              note={
                <Trans>
                  Stored in the manifest, as a commit on <Name>{branch}</Name>
                </Trans>
              }
              action={t`Save`}
              blocked={locked}
              disabled={same.about || manifest.saving}
              form={about}
            >
              <about.Field name="text">
                {(field) => (
                  <Input
                    value={field.state.value}
                    onChange={(event) => field.handleChange(event.target.value)}
                    onBlur={field.handleBlur}
                    disabled={Boolean(locked)}
                    aria-label={t`Description`}
                    placeholder={t`What the project is for`}
                  />
                )}
              </about.Field>
            </Section>
            <Section
              title={t`Git remote`}
              description={t`Every publish pushes the branches to this repository.`}
              note={
                data.remote_url ? (
                  data.remote_error ? (
                    <StatusBadge tone="destructive">{data.remote_error}</StatusBadge>
                  ) : data.remote_synced_at ? (
                    <>
                      <Trans>Pushed</Trans> <Ago at={data.remote_synced_at} />
                    </>
                  ) : (
                    t`Not pushed yet`
                  )
                ) : (
                  t`Stored on the server. Takes effect at once`
                )
              }
              action={t`Save`}
              blocked={blocked}
              disabled={update.isPending || same.remote}
              form={remote}
            >
              <FieldGroup className="gap-4">
                <remote.AppField name="url" validators={{ onSubmit: url }}>
                  {(field) => (
                    <field.TextField
                      id="remote-url"
                      label={t`Address`}
                      type="url"
                      placeholder="https://github.com/acme/churn.git"
                      disabled={Boolean(blocked)}
                    />
                  )}
                </remote.AppField>
                <remote.AppField name="token">
                  {(field) => (
                    <field.TextField
                      id="remote-token"
                      label={t`Access token`}
                      description={t`It can be replaced but never read back. A new address needs it again.`}
                      type="password"
                      autoComplete="off"
                      placeholder={t`Unchanged`}
                      disabled={Boolean(blocked)}
                    />
                  )}
                </remote.AppField>
                {data.remote_url && (
                  <ActionButton
                    type="button"
                    size="sm"
                    variant="outline"
                    className="self-start"
                    blocked={blocked}
                    disabled={sync.isPending}
                    onClick={() => sync.mutate({ path })}
                  >
                    <Trans>Push now</Trans>
                  </ActionButton>
                )}
              </FieldGroup>
            </Section>
            <Section
              title={t`Snapshot retention`}
              description={t`A daily collector deletes snapshots that nothing uses. What an environment points at is always kept.`}
              note={t`Stored on the server. Takes effect with the next collection`}
              action={t`Save`}
              blocked={blocked}
              disabled={update.isPending || same.keep}
              form={keep}
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <keep.AppField name="snapshots" validators={{ onSubmit: wholeNumber(1) }}>
                  {(field) => (
                    <field.TextField
                      id="keep-snapshots"
                      label={t`Newest snapshots per dataset and environment`}
                      type="number"
                      min={1}
                      disabled={Boolean(blocked)}
                    />
                  )}
                </keep.AppField>
                <keep.AppField name="days" validators={{ onSubmit: wholeNumber(0) }}>
                  {(field) => (
                    <field.TextField
                      id="keep-days"
                      label={t`And everything younger than (days)`}
                      type="number"
                      min={0}
                      disabled={Boolean(blocked)}
                    />
                  )}
                </keep.AppField>
              </div>
            </Section>
            <Section
              title={t`Copy the project`}
              description={t`A new project with the files on main and their history, for a try or for another team.`}
              note={t`Changes nothing here`}
              action={t`Copy…`}
              blocked={creatable("project:create")}
              form={twin}
            />
            <ExportSection />
            <Section
              destructive
              title={t`Delete the project`}
              description={t`Deletes the repository, every snapshot and model, the runs and the uploaded files. This cannot be undone.`}
              note={
                <goodbye.Field name="typed">
                  {(field) => (
                    <Input
                      value={field.state.value}
                      onChange={(event) => field.handleChange(event.target.value)}
                      onBlur={field.handleBlur}
                      placeholder={t`Type ${project} to confirm`}
                      aria-label={t`Type ${project} to confirm`}
                      className="w-64 max-w-full"
                      disabled={Boolean(allowed("project:delete"))}
                    />
                  )}
                </goodbye.Field>
              }
              action={t`Delete project`}
              blocked={allowed("project:delete")}
              disabled={!confirmed}
              form={goodbye}
            />
          </>
        )}
      </Loaded>
      <ProjectCopy source={copying && found.data ? found.data : null} onClose={() => setCopying(false)} />
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={t`Delete ${project} for good?`}
        description={[
          t`The repository, all data and all history are gone at once.`,
          ...(readers.length
            ? [
                plural(readers.length, {
                  one: `${listed(readers)} reads datasets of this project, and can no longer build them: ${lost}.`,
                  other: `${listed(readers)} read datasets of this project, and can no longer build them: ${lost}.`,
                }),
              ]
            : []),
        ].join(" ")}
        action={t`Delete project`}
        destructive
        onConfirm={() => remove.mutate({ path, body: { confirm: project, despite_readers: readers.length > 0 } })}
      />
    </Page>
  );
}
