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
  Trash2Icon,
  TriangleAlertIcon,
} from "lucide-react";
import { type ReactNode, Suspense, useEffect, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { type FlowGraph, type FlowNode, NodeIcon, useCheck, useFlowDocument } from "@/entities/flow";
import { useAllowed, useInstanceAllowed } from "@/entities/session";
import {
  branchDeleteMutation,
  branchPublishMutation,
  branchUpdateMutation,
  type ChangeGetOutput,
  changeGetOptions,
  commitListOptions,
  commitRevertMutation,
  contractGet,
  errorDetails,
  errorText,
  mergeRequestSet,
  planCreate,
  testRunMutation,
} from "@/shared/api";
import { useAppForm, useStore } from "@/shared/form";
import { ActionButton, Ago, Confirm, EmptyState, Loaded, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { plural, shortHash } from "@/shared/lib/format";
import { Alert, AlertDescription, AlertTitle } from "@/shared/ui/alert";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Checkbox } from "@/shared/ui/checkbox";
import { FieldGroup } from "@/shared/ui/field";
import { Label } from "@/shared/ui/label";
import { Skeleton } from "@/shared/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";
import { ChangeDraft } from "@/widgets/assistant";
import { CodeEditor, DiffView } from "@/widgets/code-editor";
import { type CanvasCard, cardEdges, cardShape, FlowCanvas } from "@/widgets/flow-canvas";

import { type Asked, askedOf } from "../model/contract";
import { useGraphs, useImpact } from "../model/graphs";
import { planGroups } from "../model/plan";
import { reportsSent, type Sent } from "../model/reports";
import { newlyShared, type Shared } from "../model/sharing";
import { DataChanges } from "./DataChanges";
import { ImpactCard } from "./ImpactCard";
import { ReviewCard } from "./ReviewCard";

const TONE = { added: "success", changed: "warning", removed: "destructive" } as const;
const TINT = { added: "var(--success)", changed: "var(--warning)", removed: "var(--destructive)" } as const;

/** "2 datasets and 1 transform" */
function counted(nodes: ChangeGetOutput["nodes"]): string {
  const data = nodes.filter((node) => node.role === "dataset").length;
  const transforms = nodes.length - data;
  const parts = [data ? plural(data, "dataset") : "", transforms ? plural(transforms, "transform") : ""];
  return parts.filter(Boolean).join(" and ") || "No datasets or transforms";
}

export function ChangesPage() {
  const { path, branch, isMain } = useEnvironment();
  const change = useQuery({ ...changeGetOptions({ path, query: { branch } }), enabled: !isMain });
  if (isMain) {
    return (
      <Page>
        <PageHeader title="Changes" description="What a branch brings to main, and the history of main." />
        <div data-guide="changes">
          <EmptyState icon={GitBranchIcon} title="main is what the others are compared with">
            Switch to a branch to see its changes and publish them.
          </EmptyState>
        </div>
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
  const instance = useInstanceAllowed();
  /** The commit that an administrator of the instance publishes without the approval that is missing. */
  const [alone, setAlone] = useState("");
  const unreviewed = alone === change.head;
  const client = useQueryClient();
  const navigate = useNavigate();
  const check = useCheck();
  const [file, setFile] = useState<string | null>(null);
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
  const impact = useImpact(change);
  const contract = useQuery({
    queryKey: ["contract", project, change.head],
    queryFn: async () => (await contractGet({ path, query: { branch }, throwOnError: true })).data,
    enabled: !prod("dataset:read") && change.behind === 0 && change.files.length > 0,
    retry: false,
  });
  const asked = askedOf(change.review, contract.data);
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
    onSuccess: async ({ run, missing }) => {
      toast.success(`${branch} is published. prod follows the new main`);
      if (missing.length) {
        toast.warning(`There is no project ${missing.join(" and no project ")}`, {
          description: "The files share a dataset with it, or read one from it. Correct the name, or take it out.",
          duration: Number.POSITIVE_INFINITY,
          closeButton: true,
        });
      }
      await client.invalidateQueries();
      if (run) void navigate({ to: "/projects/$project/runs/$run", params: { project, run }, search: { env: "prod" } });
    },
    onError: failed,
  });
  const describe = async ({ title, about }: { title: string; about: string }) => {
    if (title.trim() && (title !== change.request?.title || about !== change.request.description)) {
      await mergeRequestSet({ path, body: { branch, title: title.trim(), description: about }, throwOnError: true });
    }
  };
  // The description is saved whenever one of its fields is left, and the form is submitted to publish.
  const form = useAppForm({
    defaultValues: {
      title: change.request?.title ?? "",
      about: change.request?.description ?? "",
      build: true,
    },
    onSubmit: async ({ value }) => {
      await describe(value);
      publish.mutate({ path, body: { branch, build: value.build && !prod("flow:run"), unreviewed } });
    },
  });
  const keep = () => void describe(form.state.values).catch(failed);
  const build = useStore(form.store, (state) => state.values.build);
  const remove = useMutation({
    ...branchDeleteMutation(),
    onSuccess: async () => {
      toast.success(`${branch} is deleted`);
      useFlowDocument.getState().discard();
      await navigate({
        to: "/projects/$project",
        params: { project },
        search: { env: "prod" },
        ignoreBlocker: true,
      });
      await client.invalidateQueries();
    },
    onError: failed,
  });

  const conflicts = Object.keys(change.conflicts);
  const errors = check.data?.diagnostics.filter((item) => item.severity === "error") ?? [];
  const broken = tests.data?.tests.filter((item) => !item.passed) ?? [];
  const shown = change.files.find((item) => item.path === file) ?? change.files[0];
  const next = planGroups(plan.data?.steps ?? [], branch);
  const blocked =
    prod("flow:publish") ??
    (change.behind
      ? "Update the branch from main first"
      : errors.length
        ? "Fix the errors of the check first"
        : broken.length
          ? "Fix the flow tests first"
          : !change.ahead
            ? "Nothing to publish"
            : asked.missing && !unreviewed
              ? change.review.nameless
                ? "Nobody can approve the branch as it is"
                : "Somebody else has to approve it first"
              : undefined);

  if (!change.files.length && !change.behind) {
    return (
      <>
        <PageHeader title={`Changes on ${branch}`} />
        <EmptyState
          icon={GitCompareArrowsIcon}
          title="No changes yet"
          action={
            <Button asChild>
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
            Publish <Name>{branch}</Name>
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
          <Button variant="outline" onClick={() => setDeleting(true)}>
            <Trash2Icon /> Delete branch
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
                  {counted(change.nodes)} in {plural(change.files.length, "file")}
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
                      <Badge
                        key={node.node}
                        variant="outline"
                        className="gap-1.5 font-normal"
                        title={node.role === "dataset" ? `Dataset, ${node.type}` : `Transform, ${node.type}`}
                      >
                        <NodeIcon type={node.type} className="size-3" />
                        <span className="font-mono">{node.node}</span>
                        <span
                          className={cn(
                            node.status === "added" && "text-success-ink",
                            node.status === "removed" && "text-destructive-ink",
                            node.status === "changed" && "text-warning-ink",
                          )}
                        >
                          {node.status}
                        </span>
                      </Badge>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap gap-1 border-y bg-muted px-5 py-2">
                  {change.files.map((item) => (
                    <Button
                      key={item.path}
                      size="xs"
                      variant="ghost"
                      className="font-mono aria-current:border-border aria-current:on-main"
                      aria-current={item === shown}
                      onClick={() => setFile(item.path)}
                    >
                      {item.path}
                    </Button>
                  ))}
                </div>
                {shown && (
                  <Suspense fallback={<Skeleton className="m-5 h-80" />}>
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
          {impact.impact && (
            <ImpactCard
              impact={impact.impact}
              reports={impact.reports}
              contract={contract.data}
              approved={!asked.missing}
            />
          )}
          <DataChanges />
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>Describe it</CardTitle>
              <CardDescription>The title becomes the message of the merge.</CardDescription>
            </CardHeader>
            <CardContent className="px-5">
              <FieldGroup className="gap-4">
                <form.AppField name="title">
                  {(field) => (
                    <field.TextField id="mr-title" label="Title" onBlur={keep} placeholder={`Publish ${branch}`} />
                  )}
                </form.AppField>
                <form.AppField name="about">
                  {(field) => (
                    <field.TextAreaField
                      id="mr-about"
                      label="Description"
                      onBlur={keep}
                      placeholder="Why, and what to look at"
                    />
                  )}
                </form.AppField>
                <ChangeDraft
                  key={branch}
                  head={change.head}
                  columns={
                    impact.blocked || impact.error
                      ? { problem: impact.blocked ?? errorText(impact.error) }
                      : impact.impact && !contract.isLoading
                        ? { impact: impact.impact }
                        : undefined
                  }
                  because={asked.because}
                  text={() => form.state.values}
                  onText={({ title, about }) => {
                    form.setFieldValue("title", title);
                    form.setFieldValue("about", about);
                  }}
                />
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
                    ? `${broken[0].name}${broken[0].transform ? `, on ${broken[0].transform}` : ""}: ${broken[0].message.split("\n")[0]}`
                    : ""}
              </Gate>
              <ColumnsGate {...impact} />
              <ContractGate asked={asked} error={contract.error} />
              <SentGate sent={reportsSent(change.files)} />
              <SharedGate shared={newlyShared(change.files)} />
              <Gate
                state={change.behind ? "bad" : "good"}
                title={change.behind ? "Behind main" : "Up to date with main"}
              />
            </CardContent>
          </Card>
          <ReviewCard change={change} asked={asked} />
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>
                Plan for <Name>prod</Name>
              </CardTitle>
              <CardDescription>What the next build of prod does after the merge</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 px-5 text-sm">
              {plan.error ? (
                <p className="text-destructive-ink">{errorText(plan.error)}</p>
              ) : !plan.data ? (
                <p className="text-muted-foreground">
                  {prod("run:read") ?? (change.behind ? "It shows once the branch is up to date." : "Planning…")}
                </p>
              ) : (
                <>
                  <PlanLine label="Builds" data={next.builds} />
                  <PlanLine
                    label="Takes from the branch"
                    data={next.taken}
                    hint="Built already with the same fingerprint, so nothing is computed again"
                  />
                  <PlanLine
                    label="Has already"
                    data={next.there}
                    hint="Built before with the same fingerprint, so nothing is computed again"
                  />
                  <PlanLine label="Stays as it is" data={next.stays} />
                  <PlanLine label="Keeps" data={next.keeps} />
                </>
              )}
              <form.Field name="build">
                {(field) => (
                  <Label className="pt-2 font-normal">
                    <Checkbox
                      checked={field.state.value}
                      disabled={Boolean(prod("flow:run"))}
                      onCheckedChange={(on) => field.handleChange(on === true)}
                    />
                    Build prod right after publishing
                  </Label>
                )}
              </form.Field>
              {asked.missing && !instance("instance:admin") && (
                <Label className="items-start leading-snug font-normal">
                  <Checkbox checked={unreviewed} onCheckedChange={(on) => setAlone(on === true ? change.head : "")} />
                  <span>
                    Publish without a review
                    <span className="block text-muted-foreground">
                      You may, as an administrator. The audit log says that you did.
                    </span>
                  </span>
                </Label>
              )}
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
        title={`Publish ${branch} to prod?`}
        description={`${counted(change.nodes)} ${change.nodes.length === 1 ? "changes" : "change"} in main. ${build ? `prod then builds ${plural(next.builds.length, "dataset")}.` : "prod changes with its next build."}`}
        action="Publish"
        onConfirm={() => void form.handleSubmit().catch(failed)}
      />
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${branch}?`}
        description={`Its ${plural(change.ahead, "unpublished commit")} and its environment are gone for good. Snapshots that nothing else uses are collected later.`}
        action="Delete branch"
        destructive
        onConfirm={() => remove.mutate({ path, body: { name: branch } })}
      />
    </>
  );
}

type GateProps = { state: "good" | "warn" | "bad" | "open"; title: string; children?: ReactNode };

const Gate = ({ state, title, children }: GateProps) => (
  <div className="flex items-start gap-2 text-sm">
    {state === "good" ? (
      <CircleCheckIcon className="mt-0.5 size-4 shrink-0 text-success-ink" />
    ) : state === "warn" ? (
      <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-warning-ink" />
    ) : state === "bad" ? (
      <CircleXIcon className="mt-0.5 size-4 shrink-0 text-destructive-ink" />
    ) : (
      <MinusCircleIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
    )}
    <div className="min-w-0">
      <div className="font-bold">{title}</div>
      {children && <div className="wrap-break-word text-muted-foreground">{children}</div>}
    </div>
  </div>
);

/** Whether the branch takes something away that others may count on. This alone does not stop anybody from publishing. */
function ColumnsGate({ impact, reports, blocked, error }: ReturnType<typeof useImpact>) {
  if (blocked || error)
    return (
      <Gate state="open" title="Columns were not compared">
        {blocked ? `${blocked} in prod` : errorText(error)}
      </Gate>
    );
  if (!impact) return <Gate state="open" title="Comparing the columns with prod…" />;
  const { losses, unknown } = impact;
  const still = new Set([
    ...losses.flatMap((loss) =>
      loss.readers.filter((reader) => reader.now === "reads" || reader.now === "unknown").map((reader) => reader.node),
    ),
    ...reports.flatMap((uses) => uses.filter((use) => use.now === "reads").map((use) => `reports/${use.name}`)),
  ]);
  if (losses.length)
    return (
      <Gate
        state="warn"
        title={`${plural(losses.length, "column")} ${losses.length === 1 ? "goes away or changes" : "go away or change"}`}
      >
        {still.size > 0 && `${plural(still.size, "reader")} may still count on ${losses.length === 1 ? "it" : "them"}`}
      </Gate>
    );
  return (
    <Gate state={unknown.length ? "open" : "good"} title="No column goes away">
      {unknown.length > 0 && `As far as is known: ${plural(unknown.length, "dataset")} could not be compared`}
    </Gate>
  );
}

/** Whether a certified dataset loses something, which takes a second person. It is there only if there is a reason. */
function ContractGate({ asked: { because, missing }, error }: { asked: Asked; error: unknown }) {
  if (error)
    return (
      <Gate state="open" title="What others count on was not checked">
        {errorText(error)}
      </Gate>
    );
  if (!because.length) return null;
  return (
    <Gate state={missing ? "bad" : "good"} title={missing ? "Needs an approval" : "Approved by somebody else"}>
      {`Others count on it: ${because[0]}${because.length > 1 ? `, and ${because.length - 1} more` : ""}`}
    </Gate>
  );
}

/** Whether the numbers of a report go to somebody new. Whoever publishes the branch decides that they do. */
const SentGate = ({ sent }: { sent: Sent[] }) =>
  sent.length > 0 && (
    <Gate state="warn" title={`Sends ${sent.length === 1 ? "a report" : `${sent.length} reports`} by e-mail`}>
      {sent.map(({ title, to }) => `${title} goes to ${to.join(", ")}. `).join("")}
      Whoever gets it sees the numbers.
    </Gate>
  );

/** Whether other projects get to read something new. Whoever publishes the branch decides that they may. */
const SharedGate = ({ shared }: { shared: Shared[] }) =>
  shared.length > 0 && (
    <Gate state="warn" title={`Shares ${plural(shared.length, "dataset")} with other projects`}>
      {shared.map(({ dataset, projects }) => `${dataset} with ${projects.join(", ")}. `).join("")}
      Whoever can build there gets to see all of its rows, once prod is built as the files say now. Rows from before
      stay here.
    </Gate>
  );

/** One action of the plan, with the datasets it is taken on. */
const PlanLine = ({ label, data, hint }: { label: string; data: string[]; hint?: string }) =>
  data.length > 0 && (
    <div>
      <div className="flex justify-between">
        <span className="text-muted-foreground">{label}</span>
        <span className="tabular-nums">{plural(data.length, "dataset")}</span>
      </div>
      <div className="font-mono text-xs wrap-break-word">{data.join(", ")}</div>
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
    <Card className="gap-4 overflow-hidden py-5 shadow-[4px_4px_0_0_var(--warning)]">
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

/** Added, changed and removed datasets and transforms on one graph. The rest is dimmed. */
function DiffGraph({ change }: { change: ChangeGetOutput }) {
  const { branch } = useEnvironment();
  const graphs = useGraphs(change);
  if (!graphs) return <Skeleton className="m-5 h-80" />;
  const { after, before } = graphs;
  const status = Object.fromEntries(change.nodes.map((node) => [node.node, node.status]));
  const gone = (name: string) => status[name] === "removed" && !after.byName[name];
  const shown: [FlowNode, FlowGraph][] = [
    ...after.nodes.map((node): [FlowNode, FlowGraph] => [node, after]),
    ...before.nodes.filter((node) => gone(node.name)).map((node): [FlowNode, FlowGraph] => [node, before]),
  ];
  const cards: CanvasCard[] = shown.map(([node, graph]) => {
    const state = status[node.name];
    return {
      id: node.name,
      title: node.name,
      ...cardShape(node, graph),
      detail: node.role === "dataset" ? node.kind || "table" : node.type,
      state: state ?? "unchanged",
      tone: state ? TONE[state] : "neutral",
      reason: state ? `${state} on ${branch}` : "The same as on main",
      dimmed: !state,
      tint: state ? TINT[state] : undefined,
    };
  });
  const known = new Set(cards.map((card) => card.id));
  const edges = [
    ...cardEdges(after),
    ...cardEdges(before).filter((edge) => gone(edge.source) || gone(edge.target)),
  ].filter((edge) => known.has(edge.source) && known.has(edge.target));
  return (
    <div className="h-112 border-t">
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
        <ul className="divide-y divide-border/20">
          {all.slice(0, limit ?? 30).map((commit) => (
            <li key={commit.id} className="flex items-center gap-4 py-2.5 text-sm">
              <span className="font-mono text-[0.8125rem] text-muted-foreground">{shortHash(commit.id)}</span>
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
