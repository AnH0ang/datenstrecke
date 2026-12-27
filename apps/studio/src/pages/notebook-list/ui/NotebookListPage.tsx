import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Field, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@datenstrecke/ui/components/item";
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
import { every, Form, identifier, required, useAppForm } from "@/shared/form";
import { ActionButton, Ago, Combobox, EmptyState, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { capital } from "@/shared/lib/text";

export function NotebookListPage() {
  const { path, query, project, env, branch, isMain, allowed } = useEnvironment();
  const { data: session } = useSession();
  const navigate = useNavigate();
  const client = useQueryClient();
  const options = notebookListOptions({ path, query });
  const notebooks = useQuery({ ...options, refetchInterval: 10_000 });
  const { data: nodes } = useQuery(nodeListOptions({ path, query }));
  const [creating, setCreating] = useState(false);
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
      void client.invalidateQueries({ queryKey: options.queryKey });
      start.mutate({ path, query, body: { path: created } });
    },
  });
  const form = useAppForm({
    defaultValues: { name: "", dataset: "" },
    onSubmit: ({ value, formApi }) =>
      create.mutate(
        { path, body: { branch, ...value } },
        // The dataset stays for the next notebook.
        { onSuccess: () => formApi.setFieldValue("name", "") },
      ),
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
        description="marimo notebooks are Python files. Explore the project's datasets in them, and use their functions in python transforms."
        actions={add}
      />
      <Loaded query={notebooks}>
        {({ notebooks: files, sessions }) => (
          <>
            {sessions.length > 0 && (
              <Card className="gap-4 py-5">
                <CardHeader className="px-5">
                  <CardTitle>Running sessions</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 px-5">
                  {sessions.map((item) => {
                    const mine = item.owner_id === session?.user?.id;
                    return (
                      <div key={item.id} className="flex flex-wrap items-center gap-3 text-sm">
                        <span className="font-mono text-[13px]">{item.path.replace("notebooks/", "")}</span>
                        <StatusBadge tone={item.status === "running" ? "success" : "info"}>
                          {capital(item.status)}
                        </StatusBadge>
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
              <div className="grid gap-4 md:grid-cols-2">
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
              <EmptyState icon={BookOpenIcon} title={`No notebooks on ${branch}`} action={add}>
                Start one from a dataset. It opens inside the Studio, next to the flow.
              </EmptyState>
            )}
          </>
        )}
      </Loaded>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent>
          <Form form={form} className="grid gap-6">
            <DialogHeader>
              <DialogTitle>New notebook</DialogTitle>
              <DialogDescription>
                It is committed to {branch}, and what you change in it is committed when the session stops.
              </DialogDescription>
            </DialogHeader>
            <FieldGroup>
              <form.AppField name="name" validators={{ onSubmit: every(required, identifier) }}>
                {(field) => (
                  <field.TextField
                    id="notebook-name"
                    label="Name"
                    description="Lower-case letters, digits and _"
                    error={create.isError ? errorText(create.error) : undefined}
                    autoFocus
                    className="font-mono"
                    placeholder="explore_features"
                  />
                )}
              </form.AppField>
              <form.Field name="dataset">
                {(field) => (
                  <Field>
                    <FieldLabel>Start with a dataset</FieldLabel>
                    <Combobox
                      value={field.state.value}
                      onChange={field.handleChange}
                      options={[
                        { value: "", label: "Empty" },
                        ...(nodes?.nodes ?? [])
                          .filter((node) => node.role === "dataset" && node.kind === "table" && node.snapshot)
                          .map((node) => ({ value: node.node })),
                      ]}
                      placeholder="Empty"
                    />
                  </Field>
                )}
              </form.Field>
            </FieldGroup>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreating(false)}>
                Cancel
              </Button>
              <form.Subscribe selector={(state) => !state.values.name}>
                {(empty) => (
                  <Button type="submit" disabled={empty || create.isPending}>
                    Create and open
                  </Button>
                )}
              </form.Subscribe>
            </DialogFooter>
          </Form>
        </DialogContent>
      </Dialog>
    </Page>
  );
}
