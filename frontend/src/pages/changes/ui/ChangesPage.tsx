import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { cn } from "cn";
import {
  CircleCheckIcon,
  CircleXIcon,
  GitBranchIcon,
  GitCompareArrowsIcon,
  MinusCircleIcon,
  RotateCcwIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { type ReactNode, Suspense, useEffect, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { graphDerive, NodeIcon, useCheck } from "@/entities/flow";
import { useAllowed } from "@/entities/session";
import {
  branchDeleteMutation,
  branchPublishMutation,
  branchUpdateMutation,
  type ChangeGetOutput,
  changeGetOptions,
  commitListOptions,
  commitRevertMutation,
  errorDetails,
  errorText,
  flowFileListOptions,
  mergeRequestSet,
  planCreate,
  testRunMutation,
} from "@/shared/api";
import { ActionButton, Ago, Confirm, EmptyState, Loaded, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { plural, shortHash } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Checkbox } from "@/shared/ui/checkbox";
import { Field, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Skeleton } from "@/shared/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { Textarea } from "@/shared/ui/textarea";
import { CodeEditor, DiffView } from "@/widgets/code-editor";
import { type CanvasCard, FlowCanvas } from "@/widgets/flow-canvas";

const TONE = { added: "success", changed: "warning", removed: "destructive" } as const;

export function ChangesPage() {
  const { path, branch, isMain } = useEnvironment();
  const change = useQuery({ ...changeGetOptions({ path, query: { branch } }), enabled: !isMain });
  if (isMain) {
    return (
      <Page>
        <PageHeader title="Changes" description="What a branch brings to main, and the history of main." />
        <EmptyState icon={GitBranchIcon} title="main is what the others are compared with">
          Switch to a branch to see its changes and publish them.
        </EmptyState>
        <History />
      </Page>
    );
  }
  return (
    <Page>
      <Loaded query={change}>{(data) => <Changes change={data} />}</Loaded>
    </Page>
  );
}

function Changes({ change }: { change: ChangeGetOutput }) {
  const { path, project, branch, env, allowed } = useEnvironment();
  const prod = useAllowed(project, "prod");
  const client = useQueryClient();
  const navigate = useNavigate();
  const check = useCheck();
  const [file, setFile] = useState<string | null>(null);
  const [title, setTitle] = useState(change.request?.title ?? "");
  const [about, setAbout] = useState(change.request?.description ?? "");
  const [build, setBuild] = useState(true);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const failed = (error: unknown) => toast.error(errorText(error), { description: errorDetails(error).join("\n") });
  const refresh = () => client.invalidateQueries({ queryKey: changeGetOptions({ path, query: { branch } }).queryKey });

  const plan = useQuery({
    queryKey: ["plan", project, "prod", change.head],
    queryFn: async () =>
      (await planCreate({ path, query: { env: "prod", ref: change.head }, body: { targets: [] }, throwOnError: true }))
        .data,
    enabled: !prod("run:read") && change.behind === 0 && change.files.length > 0,
    retry: false,
  });
  const tests = useMutation(testRunMutation());
  const { mutate: test } = tests;
  const mayTest = !allowed("flow:run");
  useEffect(() => {
    if (mayTest && change.files.length) test({ path: { project }, query: { env } });
  }, [mayTest, change.head, change.files.length, project, env, test]);
  const update = useMutation({
    ...branchUpdateMutation(),
    onSuccess: async () => {
      toast.success(`${branch} has the newest main`);
      await Promise.all([refresh(), client.invalidateQueries({ queryKey: ["check", project] })]);
    },
    onError: failed,
  });
  const publish = useMutation({
    ...branchPublishMutation(),
    onSuccess: async ({ run }) => {
      toast.success(`${branch} is published. prod follows the new main`);
      await client.invalidateQueries();
      if (run)
        await navigate({ to: "/projects/$project/runs/$run", params: { project, run }, search: { env: "prod" } });
    },
    onError: failed,
  });
  const describe = async () => {
    if (title.trim() && (title !== change.request?.title || about !== change.request.description)) {
      await mergeRequestSet({ path, body: { branch, title: title.trim(), description: about }, throwOnError: true });
    }
  };
  const remove = useMutation({
    ...branchDeleteMutation(),
    onSuccess: async () => {
      toast.success(`${branch} is deleted`);
      await navigate({ to: "/projects/$project", params: { project }, search: { env: "prod" } });
      await client.invalidateQueries();
    },
    onError: failed,
  });

  const conflicts = Object.keys(change.conflicts);
  const errors = check.data?.diagnostics.filter((item) => item.severity === "error") ?? [];
  const broken = tests.data?.tests.filter((item) => !item.passed) ?? [];
  const shown = change.files.find((item) => item.path === file) ?? change.files[0];
  const actions = (name: string) => plan.data?.steps.filter((step) => step.action === name) ?? [];
  const reused = actions("reuse").filter((step) => !step.settled);
  const blocked =
    prod("flow:publish") ??
    (change.behind
      ? "Update the branch from main first"
      : errors.length
        ? "Fix the errors of the check first"
        : !change.ahead
          ? "Nothing to publish"
          : undefined);

  if (!change.files.length && !change.behind) {
    return (
      <>
        <PageHeader
          title={
            <>
              Changes on <span className="font-mono">{branch}</span>
            </>
          }
        />
        <EmptyState
          icon={GitCompareArrowsIcon}
          title="No changes yet"
          action={
            <Button asChild size="sm">
              <Link to="/projects/$project" params={{ project }} search={{ env }}>
                Open the flow
              </Link>
            </Button>
          }
        >
          Saved edits of this branch show up here, with the plan that publishing them causes in prod.
        </EmptyState>
        <History />
      </>
    );
  }
  return (
    <>
      <PageHeader
        title={
          <>
            Publish <span className="font-mono">{branch}</span>
          </>
        }
        badges={
          <>
            <StatusBadge tone="info">{plural(change.ahead, "commit")} ahead</StatusBadge>
            {change.behind > 0 && <StatusBadge tone="warning">{change.behind} behind</StatusBadge>}
          </>
        }
        description="Merges this branch into main. The prod environment follows main."
        actions={
          <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => setDeleting(true)}>
            Delete branch
          </Button>
        }
      />
      {change.behind > 0 && (
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>main has {plural(change.behind, "newer commit")}</AlertTitle>
          <AlertDescription>
            {conflicts.length
              ? "Both sides changed the same lines. Resolve them below, then update."
              : "Bring them into the branch, so that the check sees what prod will get."}
            {!conflicts.length && (
              <ActionButton
                size="sm"
                variant="outline"
                className="mt-2"
                blocked={allowed("flow:write")}
                disabled={update.isPending}
                onClick={() => update.mutate({ path, body: { branch } })}
              >
                Update from main
              </ActionButton>
            )}
          </AlertDescription>
        </Alert>
      )}
      {conflicts.length > 0 && (
        <Conflicts
          conflicts={change.conflicts}
          pending={update.isPending}
          onResolve={(resolutions) => update.mutate({ path, body: { branch, resolutions } })}
        />
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-6">
          <Card className="gap-4 overflow-hidden pt-5 pb-0">
            <Tabs defaultValue="files" className="gap-4">
              <CardHeader className="px-5">
                <CardTitle>What changes</CardTitle>
                <CardDescription>
                  {plural(change.nodes.length, "node")} in {plural(change.files.length, "file")}
                </CardDescription>
                <CardAction>
                  <TabsList>
                    <TabsTrigger value="files">Text</TabsTrigger>
                    <TabsTrigger value="graph">Graph</TabsTrigger>
                    <TabsTrigger value="commits">Commits</TabsTrigger>
                  </TabsList>
                </CardAction>
              </CardHeader>
              <TabsContent value="files">
                {change.nodes.length > 0 && (
                  <div className="flex flex-wrap gap-2 px-5 pb-4">
                    {change.nodes.map((node) => (
                      <Badge key={node.node} variant="outline" className="gap-1.5 font-normal">
                        <NodeIcon type={node.type} className="size-3" />
                        <span className="font-mono">{node.node}</span>
                        <span
                          className={cn(
                            node.status === "added" && "text-success",
                            node.status === "removed" && "text-destructive",
                            node.status === "changed" && "text-warning",
                          )}
                        >
                          {node.status}
                        </span>
                      </Badge>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap gap-1 border-y bg-muted/40 px-4 py-2">
                  {change.files.map((item) => (
                    <Button
                      key={item.path}
                      size="xs"
                      variant={item === shown ? "secondary" : "ghost"}
                      className="font-mono"
                      onClick={() => setFile(item.path)}
                    >
                      {item.path}
                    </Button>
                  ))}
                </div>
                {shown && (
                  <Suspense fallback={<Skeleton className="m-4 h-80" />}>
                    <DiffView
                      path={shown.path}
                      before={shown.before ?? ""}
                      after={shown.after ?? ""}
                      className="h-96"
                    />
                  </Suspense>
                )}
              </TabsContent>
              <TabsContent value="graph">
                <DiffGraph change={change} />
              </TabsContent>
              <TabsContent value="commits" className="px-5 pb-5">
                <Commits limit={change.ahead} />
              </TabsContent>
            </Tabs>
          </Card>
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>Describe it</CardTitle>
              <CardDescription>The title becomes the message of the merge.</CardDescription>
            </CardHeader>
            <CardContent className="px-5">
              <FieldGroup className="gap-4">
                <Field>
                  <FieldLabel htmlFor="mr-title">Title</FieldLabel>
                  <Input
                    id="mr-title"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    onBlur={() => void describe().catch(failed)}
                    placeholder={`Publish ${branch}`}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="mr-about">Description</FieldLabel>
                  <Textarea
                    id="mr-about"
                    value={about}
                    onChange={(event) => setAbout(event.target.value)}
                    onBlur={() => void describe().catch(failed)}
                    placeholder="Why, and what to look at"
                  />
                </Field>
              </FieldGroup>
            </CardContent>
          </Card>
        </div>
        <div className="space-y-6">
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>Before publishing</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 px-5">
              <Gate
                state={check.isError ? "bad" : !check.data ? "open" : errors.length ? "bad" : "good"}
                title={
                  check.isError
                    ? "The check did not run"
                    : !check.data
                      ? "Checking…"
                      : errors.length
                        ? plural(errors.length, "problem")
                        : "Check passed"
                }
              >
                {check.isError
                  ? errorText(check.error)
                  : (errors[0]?.message ??
                    (check.data
                      ? `${plural(Object.keys(check.data.schemas).length, "schema")} derived. It runs again with the connections of prod.`
                      : ""))}
              </Gate>
              <Gate
                state={tests.isError ? "bad" : !tests.data ? "open" : broken.length ? "bad" : "good"}
                title={
                  tests.isError
                    ? "The flow tests did not run"
                    : !tests.data
                      ? mayTest
                        ? "Testing…"
                        : "Flow tests were not run"
                      : !tests.data.tests.length
                        ? "No flow tests"
                        : broken.length
                          ? `${broken.length} of ${tests.data.tests.length} flow tests fail`
                          : `${plural(tests.data.tests.length, "flow test")} passed`
                }
              >
                {tests.isError
                  ? errorText(tests.error)
                  : broken[0]
                    ? `${broken[0].name}: ${broken[0].message.split("\n")[0]}`
                    : ""}
              </Gate>
              <Gate
                state={change.behind ? "bad" : "good"}
                title={change.behind ? "Behind main" : "Up to date with main"}
              />
            </CardContent>
          </Card>
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>
                Plan for <span className="font-mono">prod</span>
              </CardTitle>
              <CardDescription>What the next build of prod does after the merge</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 px-5 text-sm">
              {plan.error ? (
                <p className="text-destructive">{errorText(plan.error)}</p>
              ) : !plan.data ? (
                <p className="text-muted-foreground">
                  {prod("run:read") ?? (change.behind ? "It shows once the branch is up to date." : "Planning…")}
                </p>
              ) : (
                <>
                  <PlanLine label="Builds" nodes={actions("build").map((step) => step.node)} />
                  <PlanLine
                    label="Takes from the branch"
                    nodes={reused.map((step) => step.node)}
                    hint="Built already with the same fingerprint, so nothing is computed again"
                  />
                  <PlanLine
                    label="Stays as it is"
                    nodes={actions("reuse")
                      .filter((step) => step.settled)
                      .map((step) => step.node)}
                  />
                  <PlanLine label="Keeps" nodes={actions("keep").map((step) => step.node)} />
                </>
              )}
              <Label className="pt-2 text-sm font-normal tracking-normal normal-case">
                <Checkbox
                  checked={build}
                  disabled={Boolean(prod("flow:run"))}
                  onCheckedChange={(on) => setBuild(on === true)}
                />
                Build prod right after publishing
              </Label>
              <ActionButton
                className="w-full"
                blocked={blocked}
                disabled={publish.isPending}
                onClick={() => setConfirming(true)}
              >
                {publish.isPending ? "Checking and merging…" : "Publish to prod"}
              </ActionButton>
            </CardContent>
          </Card>
        </div>
      </div>
      <Confirm
        open={confirming}
        onOpenChange={setConfirming}
        title={
          <>
            Publish <span className="font-mono">{branch}</span> to prod?
          </>
        }
        description={`${plural(change.nodes.length, "node")} change in main. ${build ? `prod then builds ${plural(actions("build").length, "node")}.` : "prod changes with its next build."}${broken.length ? ` ${plural(broken.length, "flow test")} still fail.` : ""}`}
        action="Publish"
        onConfirm={() => {
          void describe()
            .then(() => publish.mutate({ path, body: { branch, build: build && !prod("flow:run") } }))
            .catch(failed);
        }}
      />
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={
          <>
            Delete <span className="font-mono">{branch}</span>?
          </>
        }
        description={`Its ${plural(change.ahead, "unpublished commit")} and its environment are gone for good. Snapshots that nothing else uses are collected later.`}
        action="Delete branch"
        destructive
        onConfirm={() => remove.mutate({ path, body: { name: branch } })}
      />
    </>
  );
}

const Gate = ({ state, title, children }: { state: "good" | "bad" | "open"; title: string; children?: ReactNode }) => (
  <div className="flex items-start gap-2 text-sm">
    {state === "good" ? (
      <CircleCheckIcon className="mt-0.5 size-4 shrink-0 text-success" />
    ) : state === "bad" ? (
      <CircleXIcon className="mt-0.5 size-4 shrink-0 text-destructive" />
    ) : (
      <MinusCircleIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
    )}
    <div className="min-w-0">
      <div className="font-medium">{title}</div>
      {children && <div className="break-words text-muted-foreground">{children}</div>}
    </div>
  </div>
);

const PlanLine = ({ label, nodes, hint }: { label: string; nodes: string[]; hint?: string }) =>
  nodes.length > 0 && (
    <div>
      <div className="flex justify-between">
        <span className="text-muted-foreground">{label}</span>
        <span className="tabular-nums">{plural(nodes.length, "node")}</span>
      </div>
      <div className="font-mono text-xs break-words">{nodes.join(", ")}</div>
      {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
    </div>
  );

function Conflicts({
  conflicts,
  pending,
  onResolve,
}: {
  conflicts: Record<string, string>;
  pending: boolean;
  onResolve: (resolutions: Record<string, string>) => void;
}) {
  const [texts, setTexts] = useState(conflicts);
  const open = Object.values(texts).some((text) => /^(<{7}|={7}|>{7})/m.test(text));
  return (
    <Card className="gap-4 overflow-hidden py-5 ring-warning/50">
      <CardHeader className="px-5">
        <CardTitle>Resolve {plural(Object.keys(conflicts).length, "file")}</CardTitle>
        <CardDescription>
          Keep what is right and remove the lines with &lt;&lt;&lt;&lt;&lt;&lt;&lt;, ======= and
          &gt;&gt;&gt;&gt;&gt;&gt;&gt;.
        </CardDescription>
        <CardAction>
          <Button size="sm" disabled={open || pending} onClick={() => onResolve(texts)}>
            Update with this
          </Button>
        </CardAction>
      </CardHeader>
      {Object.entries(conflicts).map(([path, text]) => (
        <div key={path} className="border-t">
          <div className="px-5 py-2 font-mono text-xs text-muted-foreground">{path}</div>
          <Suspense fallback={<Skeleton className="m-4 h-64" />}>
            <CodeEditor
              path={path}
              value={texts[path] ?? text}
              onChange={(next) => setTexts((before) => ({ ...before, [path]: next }))}
              className="h-72"
            />
          </Suspense>
        </div>
      ))}
    </Card>
  );
}

/** Added, changed and removed nodes on one graph. The rest is dimmed. */
function DiffGraph({ change }: { change: ChangeGetOutput }) {
  const { path, branch } = useEnvironment();
  const { data } = useQuery(flowFileListOptions({ path, query: { ref: branch } }));
  if (!data) return <Skeleton className="m-5 h-80" />;
  const after = graphDerive(Object.fromEntries(data.files.map((file) => [file.path, file.content])));
  const before = graphDerive(Object.fromEntries(change.files.map((file) => [file.path, file.before ?? ""])));
  const status = Object.fromEntries(change.nodes.map((node) => [node.node, node.status]));
  const removed = before.nodes.filter((node) => status[node.name] === "removed");
  const cards: CanvasCard[] = [...after.nodes, ...removed].map((node) => {
    const state = status[node.name];
    return {
      id: node.name,
      title: node.name,
      type: node.type,
      detail: node.type,
      state: state ?? "unchanged",
      tone: state ? TONE[state] : "neutral",
      reason: state ? `${state} on ${branch}` : "The same as on main",
      outputs: node.outputs,
      dimmed: !state,
      tint: state
        ? { added: "var(--success)", changed: "var(--warning)", removed: "var(--destructive)" }[state]
        : undefined,
    };
  });
  const known = new Set(cards.map((card) => card.id));
  const edges = [
    ...after.edges,
    ...before.edges.filter((edge) => status[edge.source] === "removed" || status[edge.target] === "removed"),
  ].filter((edge) => known.has(edge.source) && known.has(edge.target));
  return (
    <div className="h-[28rem] border-t">
      <FlowCanvas
        graphId={`diff:${change.head}`}
        cards={cards}
        edges={edges}
        selected={[]}
        onSelect={() => undefined}
        minimap={false}
      />
    </div>
  );
}

function Commits({ limit }: { limit?: number }) {
  const { path, branch, isMain, allowed } = useEnvironment();
  const client = useQueryClient();
  const commits = useQuery(commitListOptions({ path, query: { ref: branch } }));
  const revert = useMutation({
    ...commitRevertMutation(),
    onSuccess: async () => {
      toast.success("The commit is reverted with a new one");
      await client.invalidateQueries();
    },
    onError: (error) => toast.error(errorText(error)),
  });
  return (
    <Loaded query={commits} rows={3}>
      {({ commits: all }) => (
        <ul className="divide-y">
          {all.slice(0, limit ?? 30).map((commit) => (
            <li key={commit.id} className="flex items-center gap-4 py-2.5 text-sm">
              <span className="font-mono text-[13px] text-muted-foreground">{shortHash(commit.id)}</span>
              <span className="min-w-0 flex-1 truncate">{commit.message.split("\n")[0]}</span>
              <span className="shrink-0 text-xs text-muted-foreground">
                {commit.author}, <Ago at={commit.created_at} />
              </span>
              {!isMain && commit.parents.length > 0 && (
                <ActionButton
                  size="xs"
                  variant="ghost"
                  blocked={allowed("flow:write")}
                  disabled={revert.isPending}
                  onClick={() => revert.mutate({ path, body: { branch, commit: commit.id } })}
                >
                  <RotateCcwIcon /> Revert
                </ActionButton>
              )}
            </li>
          ))}
        </ul>
      )}
    </Loaded>
  );
}

const History = () => (
  <Card className="gap-2 py-5">
    <CardHeader className="px-5">
      <CardTitle>History</CardTitle>
    </CardHeader>
    <CardContent className="px-5">
      <Commits />
    </CardContent>
  </Card>
);
