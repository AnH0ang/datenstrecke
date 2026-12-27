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
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import { errorText, type Pool, poolDeleteMutation, poolListOptions, poolSetMutation } from "@/shared/api";
import { every, Form, key, required, useAppForm } from "@/shared/form";
import { ActionButton, Ago, Code, Confirm, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { plural } from "@/shared/lib/format";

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
        title="Pools"
        description="A pool is a named group of workers. A transform chooses one, for example for more memory."
        actions={
          <ActionButton blocked={blocked} onClick={() => setDraft(FRESH)}>
            <PlusIcon /> New pool
          </ActionButton>
        }
      />
      <Loaded query={pools}>
        {({ pools: all }) => (
          <div className="grid gap-4 md:grid-cols-2">
            {all.map((pool) => (
              <Card key={pool.id} className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle className="flex items-center gap-2 font-mono text-[15px]">
                    {pool.name}
                    <StatusBadge
                      tone={!pool.reachable ? "warning" : pool.workers.length ? "success" : "destructive"}
                      className="font-sans"
                    >
                      {!pool.reachable ? "Unknown" : pool.workers.length ? "Online" : "Offline"}
                    </StatusBadge>
                  </CardTitle>
                  <CardDescription>{pool.description || "No description"}</CardDescription>
                  {!blocked && (
                    <CardAction className="space-x-1">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setDraft({ name: pool.name, description: pool.description, known: true })}
                      >
                        Edit
                      </Button>
                      {!["default", "interactive"].includes(pool.name) && (
                        <Button size="sm" variant="ghost" onClick={() => setDeleting(pool)}>
                          Delete
                        </Button>
                      )}
                    </CardAction>
                  )}
                </CardHeader>
                <CardContent className="space-y-2 px-5 text-sm">
                  <p className="text-muted-foreground">
                    {plural(pool.workers.length, "worker")} · {plural(pool.running, "step")} running
                  </p>
                  {pool.workers.map((worker) => (
                    <div key={worker.identity} className="flex items-baseline justify-between gap-4 text-xs">
                      <span className="truncate font-mono">{worker.identity}</span>
                      <span className="shrink-0 text-muted-foreground">
                        seen <Ago at={worker.seen_at} />
                      </span>
                    </div>
                  ))}
                  {pool.reachable && !pool.workers.length && (
                    <p className="text-muted-foreground">
                      Start a worker with <Code>manage.py worker --pool {pool.name}</Code>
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
        title={`Delete the pool ${deleting?.name ?? ""}?`}
        description="Transforms that name it wait until a pool with this name is back."
        action="Delete"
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
        <DialogTitle>{known ? `Edit ${pool.name}` : "New pool"}</DialogTitle>
        <DialogDescription>The pool works as soon as a worker with its name is running.</DialogDescription>
      </DialogHeader>
      <FieldGroup>
        <form.AppField name="name" validators={{ onSubmit: every(required, key) }}>
          {(field) => (
            <field.TextField id="pool-name" label="Name" disabled={known} className="font-mono" placeholder="highmem" />
          )}
        </form.AppField>
        <form.AppField name="description">
          {(field) => (
            <field.TextField id="pool-about" label="Description" placeholder="64 GB machines for wide joins" />
          )}
        </form.AppField>
      </FieldGroup>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={pending}>
          Save
        </Button>
      </DialogFooter>
    </Form>
  );
}
