import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { BookOpenIcon, PlusIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { useSession } from "@/entities/session";
import {
  errorText,
  nodeListOptions,
  notebookCreateMutation,
  notebookListOptions,
  notebookSessionStartMutation,
  notebookSessionStopMutation,
} from "@/shared/api";
import { ActionButton, Ago, Combobox, EmptyState, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/shared/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/shared/ui/item";

export function NotebookListPage() {
  const { path, query, project, env, branch, isMain, allowed } = useEnvironment();
  const { data: session } = useSession();
  const navigate = useNavigate();
  const client = useQueryClient();
  const options = notebookListOptions({ path, query });
  const notebooks = useQuery({ ...options, refetchInterval: 10_000 });
  const { data: nodes } = useQuery(nodeListOptions({ path, query }));
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [dataset, setDataset] = useState("");
  const failed = (error: unknown) => toast.error(errorText(error));
  const open = (id: string) =>
    void navigate({ to: "/projects/$project/notebooks/$session", params: { project, session: id }, search: { env } });
  const start = useMutation({ ...notebookSessionStartMutation(), onSuccess: ({ id }) => open(id), onError: failed });
  const stop = useMutation({
    ...notebookSessionStopMutation(),
    onSuccess: () => {
      toast.success("The session is stopping. Its changes are committed to the branch");
      void client.invalidateQueries({ queryKey: options.queryKey });
    },
    onError: failed,
  });
  const create = useMutation({
    ...notebookCreateMutation(),
    onSuccess: ({ path: created }) => {
      setCreating(false);
      setName("");
      void client.invalidateQueries({ queryKey: options.queryKey });
      start.mutate({ path, query, body: { path: created } });
    },
  });
  const add = (
    <ActionButton
      blocked={isMain ? "main is read-only. Add notebooks on a branch" : allowed("code:write")}
      onClick={() => setCreating(true)}
    >
      <PlusIcon /> New notebook
    </ActionButton>
  );
  return (
    <Page>
      <PageHeader
        title="Notebooks"
        description="marimo notebooks are Python files. Explore the project's data in them, and use their functions as steps."
        actions={add}
      />
      <Loaded query={notebooks}>
        {({ notebooks: files, sessions }) => (
          <>
            {sessions.length > 0 && (
              <Card className="gap-3 py-5">
                <CardHeader className="px-5">
                  <CardTitle>Running sessions</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 px-5">
                  {sessions.map((item) => {
                    const mine = item.owner_id === session?.user?.id;
                    return (
                      <div key={item.id} className="flex flex-wrap items-center gap-3 text-sm">
                        <span className="font-mono text-[13px]">{item.path.replace("notebooks/", "")}</span>
                        <StatusBadge tone={item.status === "running" ? "success" : "info"}>{item.status}</StatusBadge>
                        <span className="text-muted-foreground">
                          {item.owner}, <Ago at={item.created_at} />
                        </span>
                        {mine && (
                          <span className="ml-auto flex gap-2">
                            <Button size="sm" variant="outline" onClick={() => open(item.id)}>
                              Open
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={stop.isPending}
                              onClick={() => stop.mutate({ path: { project, session: item.id }, query })}
                            >
                              Stop
                            </Button>
                          </span>
                        )}
                      </div>
                    );
                  })}
                </CardContent>
              </Card>
            )}
            {files.length ? (
              <div className="grid gap-3 md:grid-cols-2">
                {files.map((file) => (
                  <Item key={file.path} variant="outline">
                    <ItemMedia variant="icon">
                      <BookOpenIcon />
                    </ItemMedia>
                    <ItemContent>
                      <ItemTitle className="font-mono text-[13px]">{file.path.replace("notebooks/", "")}</ItemTitle>
                      <ItemDescription>
                        <Link
                          to="/projects/$project/files"
                          params={{ project }}
                          search={{ env, path: file.path }}
                          className="hover:underline"
                        >
                          View as text
                        </Link>
                      </ItemDescription>
                    </ItemContent>
                    <ItemActions>
                      <ActionButton
                        size="sm"
                        variant="outline"
                        blocked={allowed("notebook:run")}
                        disabled={start.isPending}
                        onClick={() => start.mutate({ path, query, body: { path: file.path } })}
                      >
                        Open
                      </ActionButton>
                    </ItemActions>
                  </Item>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={BookOpenIcon}
                title={
                  <>
                    No notebooks on <span className="font-mono">{branch}</span>
                  </>
                }
                action={add}
              >
                Start one from a dataset. It opens inside the Studio, next to the flow.
              </EmptyState>
            )}
          </>
        )}
      </Loaded>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <form
            className="grid gap-6"
            onSubmit={(event) => {
              event.preventDefault();
              create.mutate({ path, body: { branch, name, dataset } });
            }}
          >
            <DialogHeader>
              <DialogTitle>New notebook</DialogTitle>
              <DialogDescription>
                It is committed to {branch}, and what you change in it is committed when the session stops.
              </DialogDescription>
            </DialogHeader>
            <FieldGroup>
              <Field data-invalid={create.isError}>
                <FieldLabel htmlFor="notebook-name">Name</FieldLabel>
                <Input
                  id="notebook-name"
                  autoFocus
                  required
                  pattern="[a-z][a-z0-9_]*"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  className="font-mono"
                  placeholder="explore_features"
                />
                {create.isError ? (
                  <FieldError>{errorText(create.error)}</FieldError>
                ) : (
                  <FieldDescription>Lower-case letters, digits and _</FieldDescription>
                )}
              </Field>
              <Field>
                <FieldLabel>Start with a dataset</FieldLabel>
                <Combobox
                  value={dataset}
                  onChange={setDataset}
                  options={[
                    { value: "", label: "Empty" },
                    ...(nodes?.nodes ?? [])
                      .filter((node) => node.kind === "dataset" && node.snapshot)
                      .map((node) => ({ value: node.node })),
                  ]}
                  placeholder="Empty"
                />
              </Field>
            </FieldGroup>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreating(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!name || create.isPending}>
                Create and open
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Page>
  );
}
