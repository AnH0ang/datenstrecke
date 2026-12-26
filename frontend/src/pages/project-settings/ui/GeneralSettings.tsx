import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { manifestSet } from "@/entities/flow";
import { useManifest } from "@/features/file-save";
import {
  errorText,
  projectDeleteMutation,
  projectGetOptions,
  projectListQueryKey,
  projectSyncMutation,
  projectUpdateMutation,
} from "@/shared/api";
import { ActionButton, Ago, Confirm, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

import { Section } from "./Section";
import { textOf } from "@/shared/lib/text";

export function GeneralSettings() {
  const { path, project, branch, locked, allowed } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const found = useQuery(projectGetOptions({ path }));
  const manifest = useManifest();
  const [about, setAbout] = useState("");
  const [remote, setRemote] = useState({ url: "", token: "" });
  const [keep, setKeep] = useState({ snapshots: "5", days: "7" });
  const [typed, setTyped] = useState("");
  const [deleting, setDeleting] = useState(false);
  const written = textOf(manifest.value.description);
  useEffect(() => setAbout(written), [written]);
  useEffect(() => {
    if (!found.data) return;
    setRemote({ url: found.data.remote_url, token: "" });
    setKeep({ snapshots: String(found.data.keep_snapshots), days: String(found.data.keep_days) });
  }, [found.data]);
  const refresh = () => client.invalidateQueries({ queryKey: projectGetOptions({ path }).queryKey });
  const failed = (error: unknown) => toast.error(errorText(error));
  const update = useMutation({
    ...projectUpdateMutation(),
    onSuccess: () => {
      toast.success("Saved");
      void refresh();
    },
    onError: failed,
  });
  const sync = useMutation({
    ...projectSyncMutation(),
    onSuccess: (data) => {
      if (data.remote_error) toast.error(data.remote_error);
      else toast.success("All branches are pushed");
      void refresh();
    },
    onError: failed,
  });
  const remove = useMutation({
    ...projectDeleteMutation(),
    onSuccess: async () => {
      await navigate({ to: "/" });
      await client.invalidateQueries({ queryKey: projectListQueryKey() });
      toast.success(`${project} is deleted`);
    },
    onError: failed,
  });
  const blocked = allowed("project:update");
  return (
    <Page>
      <PageHeader
        title="General"
        description="What the project is, where it is mirrored, and how long it keeps data."
      />
      <Loaded query={found}>
        {(data) => (
          <>
            <Section
              title="Description"
              description={
                <>
                  The key of the project is <span className="font-mono text-foreground">{data.slug}</span>. It is part
                  of every address and cannot change.
                </>
              }
              note={`Stored in the manifest, as a commit on ${branch}`}
              action="Save"
              blocked={locked}
              disabled={about === written || manifest.saving}
              onSubmit={() =>
                manifest.change("Change the description", (files) => manifestSet(files, ["description"], about))
              }
            >
              <Input
                value={about}
                onChange={(event) => setAbout(event.target.value)}
                disabled={Boolean(locked)}
                aria-label="Description"
                placeholder="What the project is for"
              />
            </Section>
            <Section
              title="Git remote"
              description="Every publish pushes the branches to this repository."
              note={
                data.remote_url ? (
                  data.remote_error ? (
                    <StatusBadge tone="destructive" className="tracking-normal normal-case">
                      {data.remote_error}
                    </StatusBadge>
                  ) : data.remote_synced_at ? (
                    <>
                      Pushed <Ago at={data.remote_synced_at} />
                    </>
                  ) : (
                    "Not pushed yet"
                  )
                ) : (
                  "Stored on the server. Takes effect at once"
                )
              }
              action="Save"
              blocked={blocked}
              disabled={update.isPending || (remote.url === data.remote_url && !remote.token)}
              onSubmit={() =>
                update.mutate({
                  path,
                  body: { remote_url: remote.url, ...(remote.token ? { remote_token: remote.token } : {}) },
                })
              }
            >
              <FieldGroup className="gap-4">
                <Field>
                  <FieldLabel htmlFor="remote-url">Address</FieldLabel>
                  <Input
                    id="remote-url"
                    type="url"
                    value={remote.url}
                    onChange={(event) => setRemote({ ...remote, url: event.target.value })}
                    placeholder="https://github.com/acme/churn.git"
                    disabled={Boolean(blocked)}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="remote-token">Access token</FieldLabel>
                  <Input
                    id="remote-token"
                    type="password"
                    autoComplete="off"
                    value={remote.token}
                    onChange={(event) => setRemote({ ...remote, token: event.target.value })}
                    placeholder="Unchanged"
                    disabled={Boolean(blocked)}
                  />
                  <FieldDescription>It can be replaced but never read back.</FieldDescription>
                </Field>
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
                    Push now
                  </ActionButton>
                )}
              </FieldGroup>
            </Section>
            <Section
              title="Snapshot retention"
              description="A daily collector deletes snapshots that nothing uses. What an environment points at is always kept."
              note="Stored on the server. Takes effect with the next collection"
              action="Save"
              blocked={blocked}
              disabled={
                update.isPending ||
                (keep.snapshots === String(data.keep_snapshots) && keep.days === String(data.keep_days))
              }
              onSubmit={() =>
                update.mutate({ path, body: { keep_snapshots: Number(keep.snapshots), keep_days: Number(keep.days) } })
              }
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <Field>
                  <FieldLabel htmlFor="keep-snapshots">Newest snapshots per node and environment</FieldLabel>
                  <Input
                    id="keep-snapshots"
                    type="number"
                    min={1}
                    value={keep.snapshots}
                    onChange={(event) => setKeep({ ...keep, snapshots: event.target.value })}
                    disabled={Boolean(blocked)}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="keep-days">And everything younger than (days)</FieldLabel>
                  <Input
                    id="keep-days"
                    type="number"
                    min={0}
                    value={keep.days}
                    onChange={(event) => setKeep({ ...keep, days: event.target.value })}
                    disabled={Boolean(blocked)}
                  />
                </Field>
              </div>
            </Section>
            <Section
              destructive
              title="Delete the project"
              description="Deletes the repository, every snapshot, the runs and the uploaded files. This cannot be undone."
              note={
                <Input
                  value={typed}
                  onChange={(event) => setTyped(event.target.value)}
                  placeholder={`Type ${project} to confirm`}
                  aria-label={`Type ${project} to confirm`}
                  className="w-64 bg-background"
                  disabled={Boolean(allowed("project:delete"))}
                />
              }
              action="Delete project"
              blocked={allowed("project:delete")}
              disabled={typed !== project}
              onSubmit={() => setDeleting(true)}
            />
          </>
        )}
      </Loaded>
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={
          <>
            Delete <span className="font-mono">{project}</span> for good?
          </>
        }
        description="The repository, all data and all history are gone at once."
        action="Delete project"
        destructive
        onConfirm={() => remove.mutate({ path, body: { confirm: project } })}
      />
    </Page>
  );
}
