import { t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import { errorText, type Pool, poolDeleteMutation, poolListOptions, poolSetMutation } from "@/shared/api";
import { every, Form, key, required, useAppForm } from "@/shared/form";
import { ActionButton, Ago, Code, Confirm, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { FieldGroup } from "@datenstrecke/ui/components/field";

type Draft = { name: string; description: string; known: boolean };
const FRESH: Draft = { name: "", description: "", known: false };

export function PoolsPage() {
  const allowed = useInstanceAllowed();
  const client = useQueryClient();
  const pools = useQuery({ ...poolListOptions(), refetchInterval: 10_000 });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<Pool | null>(null);
  const settings = {
    onSuccess: () => {
      setDraft(null);
      void client.invalidateQueries({ queryKey: poolListOptions().queryKey });
    },
    onError: (error: unknown) => toast.error(errorText(error)),
  };
  const save = useMutation({ ...poolSetMutation(), ...settings });
  const remove = useMutation({ ...poolDeleteMutation(), ...settings });
  const blocked = allowed("pool:write");
  return (
    <Page>
      <PageHeader
        title={t`Pools`}
        description={t`A pool is a named group of workers. A transform chooses one, for example for more memory.`}
        actions={
          <ActionButton blocked={blocked} onClick={() => setDraft(FRESH)}>
            <PlusIcon /> <Trans>New pool</Trans>
          </ActionButton>
        }
      />
      <Loaded query={pools}>
        {({ pools: all }) => (
          <div className="grid gap-4 md:grid-cols-2">
            {all.map((pool) => (
              <Card key={pool.id} className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle className="flex items-center gap-2 font-mono text-[0.9375rem]">
                    {pool.name}
                    <StatusBadge
                      tone={!pool.reachable ? "warning" : pool.workers.length ? "success" : "destructive"}
                      className="font-sans"
                    >
                      {!pool.reachable ? t`Unknown` : pool.workers.length ? t`Online` : t`Offline`}
                    </StatusBadge>
                  </CardTitle>
                  <CardDescription>{pool.description || t`No description`}</CardDescription>
                  {!blocked && (
                    <CardAction className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setDraft({ name: pool.name, description: pool.description, known: true })}
                      >
                        <Trans>Edit</Trans>
                      </Button>
                      {!["default", "interactive"].includes(pool.name) && (
                        <Button size="sm" variant="outline" onClick={() => setDeleting(pool)}>
                          <Trans>Delete</Trans>
                        </Button>
                      )}
                    </CardAction>
                  )}
                </CardHeader>
                <CardContent className="space-y-2 px-5 text-sm">
                  <p className="text-muted-foreground">
                    <Trans>
                      <Plural value={pool.workers.length} one="# worker" other="# workers" /> ·{" "}
                      <Plural value={pool.running} one="# step" other="# steps" /> running
                    </Trans>
                  </p>
                  {pool.workers.map((worker) => (
                    <div key={worker.identity} className="flex items-baseline justify-between gap-4 text-xs">
                      <span className="truncate font-mono">{worker.identity}</span>
                      <span className="shrink-0 text-muted-foreground">
                        <Trans>seen</Trans> <Ago at={worker.seen_at} />
                      </span>
                    </div>
                  ))}
                  {pool.reachable && !pool.workers.length && (
                    <p className="text-muted-foreground">
                      <Trans>
                        Start a worker with <Code>manage.py worker --pool {pool.name}</Code>
                      </Trans>
                    </p>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </Loaded>
      <Dialog open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <DialogContent>
          <PoolForm
            draft={draft ?? FRESH}
            pending={save.isPending}
            onClose={() => setDraft(null)}
            onSubmit={(body) => save.mutate({ body })}
          />
        </DialogContent>
      </Dialog>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={t`Delete the pool ${deleting?.name ?? ""}?`}
        description={t`Transforms that name it wait until a pool with this name is back.`}
        action={t`Delete`}
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { pool: deleting.id } })}
      />
    </Page>
  );
}

/** It is there only while the dialog is open, so it starts with the draft every time. */
function PoolForm({
  draft: { known, ...pool },
  pending,
  onClose,
  onSubmit,
}: {
  draft: Draft;
  pending: boolean;
  onClose: () => void;
  onSubmit: (pool: Omit<Draft, "known">) => void;
}) {
  const form = useAppForm({ defaultValues: pool, onSubmit: ({ value }) => onSubmit(value) });
  return (
    <Form form={form} className="grid gap-6">
      <DialogHeader>
        <DialogTitle>{known ? t`Edit ${pool.name}` : t`New pool`}</DialogTitle>
        <DialogDescription>
          <Trans>The pool works as soon as a worker with its name is running.</Trans>
        </DialogDescription>
      </DialogHeader>
      <FieldGroup>
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField
              id="pool-name"
              label={t`Name`}
              disabled={known}
              className="font-mono"
              placeholder="highmem"
            />
          )}
        </form.AppField>
        <form.AppField name="description">
          {(field) => (
            <field.TextField id="pool-about" label={t`Description`} placeholder={t`64 GB machines for wide joins`} />
          )}
        </form.AppField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <Button type="submit" disabled={pending}>
          <Trans>Save</Trans>
        </Button>
      </DialogFooter>
    </Form>
  );
}
