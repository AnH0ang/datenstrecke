import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useInstanceAllowed } from "@/entities/session";
import { errorText, type Pool, poolDeleteMutation, poolListOptions, poolSetMutation } from "@/shared/api";
import { ActionButton, Ago, Confirm, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";

export function PoolsPage() {
  const allowed = useInstanceAllowed();
  const client = useQueryClient();
  const pools = useQuery({ ...poolListOptions(), refetchInterval: 10_000 });
  const [draft, setDraft] = useState<{ name: string; description: string; known: boolean } | null>(null);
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
        description="A pool is a named group of workers. A node chooses one, for example for more memory."
        actions={
          <ActionButton blocked={blocked} onClick={() => setDraft({ name: "", description: "", known: false })}>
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
                  <CardTitle className="flex items-center gap-3 font-mono text-[15px]">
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
                    {plural(pool.workers.length, "worker")} · {plural(pool.running, "node")} running
                  </p>
                  {pool.workers.map((worker) => (
                    <div key={worker.identity} className="flex justify-between font-mono text-xs">
                      {worker.identity}
                      <span className="text-muted-foreground">
                        seen <Ago at={worker.seen_at} />
                      </span>
                    </div>
                  ))}
                  {pool.reachable && !pool.workers.length && (
                    <p className="text-muted-foreground">
                      Start a worker with{" "}
                      <code className="rounded-sm bg-muted px-1 text-xs">manage.py worker --pool {pool.name}</code>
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
          <form
            className="grid gap-6"
            onSubmit={(event) => {
              event.preventDefault();
              if (draft) save.mutate({ body: { name: draft.name, description: draft.description } });
            }}
          >
            <DialogHeader>
              <DialogTitle>
                {draft?.known ? (
                  <>
                    Edit <span className="font-mono">{draft.name}</span>
                  </>
                ) : (
                  "New pool"
                )}
              </DialogTitle>
              <DialogDescription>The pool works as soon as a worker with its name is running.</DialogDescription>
            </DialogHeader>
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="pool-name">Name</FieldLabel>
                <Input
                  id="pool-name"
                  required
                  disabled={draft?.known}
                  pattern="[a-z][a-z0-9_\-]*"
                  value={draft?.name ?? ""}
                  onChange={(event) => draft && setDraft({ ...draft, name: event.target.value })}
                  className="font-mono"
                  placeholder="highmem"
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="pool-about">Description</FieldLabel>
                <Input
                  id="pool-about"
                  value={draft?.description ?? ""}
                  onChange={(event) => draft && setDraft({ ...draft, description: event.target.value })}
                  placeholder="64 GB machines for wide joins"
                />
              </Field>
            </FieldGroup>
            <DialogFooter>
              <Button type="submit" disabled={save.isPending}>
                Save
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      <Confirm
        open={deleting !== null}
        onOpenChange={() => setDeleting(null)}
        title={
          <>
            Delete the pool <span className="font-mono">{deleting?.name}</span>?
          </>
        }
        description="Nodes that name it wait until a pool with this name is back."
        action="Delete"
        destructive
        onConfirm={() => deleting && remove.mutate({ path: { pool: deleting.id } })}
      />
    </Page>
  );
}
