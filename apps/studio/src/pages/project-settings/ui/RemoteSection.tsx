import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import {
  errorText,
  type ProjectGetOutput,
  projectGetOptions,
  projectSyncMutation,
  projectUpdateMutation,
  remoteGetOptions,
} from "@/shared/api";
import { url, useAppForm, useStore } from "@/shared/form";
import { ActionButton, Ago, StatusBadge } from "@/shared/kit";
import { FieldGroup } from "@datenstrecke/ui/components/field";

import { Section } from "./Section";

/** A select cannot hold an empty value. */
const AUTO = "auto";

/** The git host of a project: where it is, whether commits come from there, and what is not the same on both sides. */
export function RemoteSection({ project }: { project: ProjectGetOutput }) {
  const { path, allowed } = useEnvironment();
  const client = useQueryClient();
  const blocked = allowed("project:update");
  const connected = Boolean(project.remote_url);
  const remote = useQuery({ ...remoteGetOptions({ path }), enabled: connected });
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: projectGetOptions({ path }).queryKey }),
      client.invalidateQueries({ queryKey: remoteGetOptions({ path }).queryKey }),
    ]);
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
    onSuccess: async (data) => {
      // A commit can have come to any page.
      await client.invalidateQueries();
      if (data.remote_error) toast.error(data.remote_error);
      else toast.success(t`The git host was asked, and the branches are compared`);
    },
    onError: failed,
  });
  const form = useAppForm({
    defaultValues: {
      url: project.remote_url,
      token: "",
      // Whoever connects a host for the first time wants both directions.
      pull: connected ? project.remote_pull : true,
      kind: project.remote_kind || AUTO,
    },
    onSubmit: ({ value }) =>
      update.mutate({
        path,
        body: {
          remote_url: value.url,
          remote_pull: Boolean(value.url) && value.pull,
          remote_kind: value.kind === AUTO ? "" : (value.kind as "github"),
          ...(value.token ? { remote_token: value.token } : {}),
        },
      }),
  });
  const same = useStore(form.store, (state) => state.isDefaultValue);
  const pull = useStore(form.store, (state) => state.values.pull);
  // What is stored now replaces what was typed, also after a save.
  useEffect(() => form.reset(), [form, project]);
  const problems = remote.data?.problems ?? [];
  return (
    <Section
      title={t`Git host`}
      description={t`A repository on GitHub, GitLab or another host that has the same branches as this project.`}
      note={
        !connected ? (
          t`Stored on the server. Takes effect at once`
        ) : project.remote_error ? (
          <StatusBadge tone="destructive">{project.remote_error}</StatusBadge>
        ) : project.remote_synced_at ? (
          <>
            <Trans>Compared</Trans> <Ago at={project.remote_synced_at} />
          </>
        ) : (
          t`Not compared yet`
        )
      }
      action={t`Save`}
      blocked={blocked}
      disabled={update.isPending || same}
      form={form}
    >
      <FieldGroup className="gap-4">
        <form.AppField name="url" validators={{ onSubmit: url }}>
          {(field) => (
            <field.TextField
              id="remote-url"
              label={t`Address`}
              type="url"
              placeholder="https://github.com/acme/churn.git"
              disabled={Boolean(blocked)}
            />
          )}
        </form.AppField>
        <form.AppField name="token">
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
        </form.AppField>
        <form.AppField name="pull">
          {(field) => (
            <field.CheckField
              label={t`Take over what changes there`}
              description={t`New commits, branches and merged pull requests come here. What reaches main there has to pass the same check as a publish, and prod then follows it.`}
            />
          )}
        </form.AppField>
        {pull && (
          <form.AppField name="kind">
            {(field) => (
              <field.SelectField
                id="remote-kind"
                label={t`Checks on pull requests`}
                description={t`The host shows on a pull request whether the branch passes the check for prod.`}
                options={[
                  { value: AUTO, label: t`By the address` },
                  { value: "github", label: "GitHub" },
                  { value: "gitlab", label: "GitLab" },
                  { value: "gitea", label: t`Gitea or Forgejo` },
                  { value: "none", label: t`None` },
                ]}
              />
            )}
          </form.AppField>
        )}
        {problems.length > 0 && (
          <div className="space-y-2 text-sm">
            <p className="font-bold">
              <Trans>Not the same on both sides</Trans>
            </p>
            <ul className="space-y-2">
              {problems.map((item) => (
                <li key={item.branch} className="rounded-md border p-3">
                  <span className="font-mono text-[0.8125rem]">{item.branch}</span>
                  <p className="wrap-break-word text-muted-foreground">{item.problem}</p>
                </li>
              ))}
            </ul>
          </div>
        )}
        {connected && (
          <ActionButton
            type="button"
            size="sm"
            variant="outline"
            className="self-start"
            blocked={blocked}
            disabled={sync.isPending}
            onClick={() => sync.mutate({ path })}
          >
            {sync.isPending ? <Trans>Comparing…</Trans> : <Trans>Compare now</Trans>}
          </ActionButton>
        )}
      </FieldGroup>
    </Section>
  );
}
