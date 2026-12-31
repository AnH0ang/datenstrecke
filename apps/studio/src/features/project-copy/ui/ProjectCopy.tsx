import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { CalendarClockIcon, KeyRoundIcon, Share2Icon, WaypointsIcon } from "lucide-react";
import type { ReactNode } from "react";

import { useAllowed } from "@/entities/session";
import {
  branchCreate,
  errorText,
  type ProjectCopyOutput,
  projectCopyMutation,
  projectListQueryKey,
} from "@/shared/api";
import { every, Form, key, required, useAppForm } from "@/shared/form";
import { Name } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Field, FieldContent, FieldDescription, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";

type Source = { slug: string; description: string };
type Props = { source: Source | null; onClose: () => void };

/** Makes a project from another one, and says what is left to do in it. */
export function ProjectCopy({ source, onClose }: Props) {
  return (
    <Dialog open={source !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        {source && <CopyForm source={source} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

/** main is read-only, so a new project opens on a branch where work can start. */
const BRANCH = "first-steps";

function CopyForm({ source, onClose }: { source: Source; onClose: () => void }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const blocked = useAllowed(source.slug, "prod")("dataset:export");
  const enter = (project: string) => {
    onClose();
    void navigate({ to: "/projects/$project", params: { project }, search: { env: BRANCH } });
  };
  const copy = useMutation({
    ...projectCopyMutation(),
    onSuccess: async ({ slug, without_secrets: open, paused, not_shared: closed, refused }) => {
      await branchCreate({ path: { project: slug }, body: { name: BRANCH, start: "main" }, throwOnError: true });
      await client.invalidateQueries({ queryKey: projectListQueryKey() });
      if (!open.length && !paused.length && !closed.length && !refused.length) enter(slug);
    },
  });
  const form = useAppForm({
    defaultValues: { slug: `${source.slug}-copy`.slice(0, 64), description: source.description, data: !blocked },
    onSubmit: ({ value: { slug, description, data } }) =>
      copy.mutate({ path: { project: source.slug }, body: { slug, description, data: data && !blocked } }),
  });
  if (copy.data) return <Ready copied={copy.data} onEnter={() => enter(copy.data.slug)} onClose={onClose} />;
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>Copy {source.slug}</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>A new project with the files on main and their history.</Trans>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup className="gap-5">
        <form.AppField name="slug" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField
              id="copy-slug"
              label={t`Key`}
              description={t`It is part of every address and cannot change.`}
              error={copy.isError ? errorText(copy.error) : undefined}
              autoFocus
              className="font-mono"
            />
          )}
        </form.AppField>
        <form.AppField name="description">
          {(field) => <field.TextField id="copy-description" label={t`Description`} />}
        </form.AppField>
        <form.Field name="data">
          {(field) => (
            <Field orientation="horizontal" data-disabled={Boolean(blocked)}>
              <Checkbox
                id="copy-data"
                checked={field.state.value && !blocked}
                onCheckedChange={(on) => field.handleChange(on === true)}
                disabled={Boolean(blocked)}
              />
              <FieldContent>
                <FieldLabel htmlFor="copy-data">
                  <Trans>Copy the uploaded files</Trans>
                </FieldLabel>
                <FieldDescription>
                  {blocked
                    ? t`Whoever makes a copy can read all of it. ${blocked} in prod`
                    : t`And the folders of connections of the type local. Without them, sources have no files to read.`}
                </FieldDescription>
              </FieldContent>
            </Field>
          )}
        </form.Field>
        <div className="space-y-2 rounded-lg border bg-muted p-3 text-sm">
          <p>
            <Trans>
              <span className="font-bold">Without their secrets:</span> the connections. They lead to the same places,
              so change the ones that the copy writes to.
            </Trans>
          </p>
          <p>
            <Trans>
              <span className="font-bold">Paused:</span> the triggers.
            </Trans>
          </p>
          <p>
            <Trans>
              <span className="font-bold">Not copied:</span> snapshots, models, and runs, which a build makes again.
              Other branches, members, notification channels, and the git remote.
            </Trans>
          </p>
        </div>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={copy.isPending}>
          {copy.isPending ? t`Copying…` : t`Copy project`}
        </Button>
      </DialogFooter>
    </Form>
  );
}

const Names = ({ of }: { of: string[] }) => (
  <>
    {of.map((name, index) => (
      <span key={name}>
        {index > 0 && ", "}
        <Name>{name}</Name>
      </span>
    ))}
  </>
);

/** The copy is there, but something in it waits for a person. */
function Ready({
  copied: { slug, without_secrets: open, paused, not_shared: closed, refused },
  onEnter,
  onClose,
}: {
  copied: ProjectCopyOutput;
  onEnter: () => void;
  onClose: () => void;
}) {
  const link = {
    params: { project: slug },
    search: { env: BRANCH },
    onClick: onClose,
    className: "text-info-ink hover:underline",
  };
  const left: { icon: ReactNode; title: ReactNode; names: string[] }[] = [
    {
      icon: <KeyRoundIcon className="size-4" />,
      title: (
        <Link to="/projects/$project/settings/connections" {...link}>
          <Trans>Enter the secrets again</Trans>
        </Link>
      ),
      names: open,
    },
    {
      icon: <CalendarClockIcon className="size-4" />,
      title: (
        <Link to="/projects/$project/triggers" {...link}>
          <Trans>Resume the triggers</Trans>
        </Link>
      ),
      names: paused,
    },
    {
      icon: <WaypointsIcon className="size-4" />,
      title: t`Ask an administrator to let it use the shared connections behind these`,
      names: refused,
    },
    {
      icon: <Share2Icon className="size-4" />,
      title: t`Ask for these datasets to be shared with ${slug} as well`,
      names: closed,
    },
  ];
  return (
    <div className="grid gap-6">
      <DialogHeader>
        <DialogTitle>
          <Trans>{slug} is ready</Trans>
        </DialogTitle>
        <DialogDescription>
          <Trans>Before it can run by itself, this is left to do:</Trans>
        </DialogDescription>
      </DialogHeader>
      <ul className="divide-y divide-border/20 text-sm">
        {left
          .filter((item) => item.names.length)
          .map((item, index) => (
            <li key={index} className="flex gap-3 py-3 first:pt-0 last:pb-0">
              <span className="mt-0.5">{item.icon}</span>
              <span>
                <span className="block font-bold">{item.title}</span>
                <span className="block text-muted-foreground">
                  <Names of={item.names} />
                </span>
              </span>
            </li>
          ))}
      </ul>
      <DialogFooter>
        <Button onClick={onEnter}>
          <Trans>Open the project</Trans>
        </Button>
      </DialogFooter>
    </div>
  );
}
