import { plural, t } from "@lingui/core/macro";
import { Plural, Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { cn } from "cn";
import {
  CircleCheckIcon,
  CircleXIcon,
  GitBranchIcon,
  GitCompareArrowsIcon,
  GitPullRequestIcon,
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
import { word } from "@/shared/i18n";
import { ActionButton, Ago, Confirm, EmptyState, Loaded, Name, Page, PageHeader, StatusBadge } from "@/shared/kit";
import { listed, shortHash } from "@/shared/lib/format";
import { capital } from "@/shared/lib/text";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@datenstrecke/ui/components/card";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { FieldGroup } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";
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
import { RemoteNote } from "./RemoteNote";
import { ReviewCard } from "./ReviewCard";

const TONE = { added: "success", changed: "warning", removed: "destructive" } as const;
const TINT = { added: "var(--success)", changed: "var(--warning)", removed: "var(--destructive)" } as const;

/** "2 datasets and 1 transform" */
function counted(nodes: ChangeGetOutput["nodes"]): string {
  const data = nodes.filter((node) => node.role === "dataset").length;
  const transforms = nodes.length - data;
  const parts = [
    data ? plural(data, { one: "# dataset", other: "# datasets" }) : "",
    transforms ? plural(transforms, { one: "# transform", other: "# transforms" }) : "",
  ];
  return listed(parts.filter(Boolean)) || t`No datasets or transforms`;
}

export function ChangesPage() {
  const { path, branch, isMain } = useEnvironment();
  const change = useQuery({ ...changeGetOptions({ path, query: { branch } }), enabled: !isMain });
  if (isMain) {
    return (
      <Page>
        <PageHeader title={t`Changes`} description={t`What a branch brings to main, and the history of main.`} />
        <div data-guide="changes">
          <EmptyState icon={GitBranchIcon} title={t`main is what the others are compared with`}>
            <Trans>Switch to a branch to see its changes and publish them.</Trans>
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
    onSuccess: async (_, { body }) => {
      const main = (body?.source ?? "main") === "main";
      toast.success(main ? t`${branch} has the newest main` : t`${branch} has what the git host has`);
      await Promise.all([refresh(), client.invalidateQueries({ queryKey: ["check", project] })]);
    },
    onError: failed,
  });
  const publish = useMutation({
    ...branchPublishMutation(),
    onSuccess: async ({ run, missing }) => {
      toast.success(t`${branch} is published. prod follows the new main`);
      if (missing.length) {
        toast.warning(t`These projects do not exist: ${missing.join(", ")}`, {
          description: t`The files share a dataset with it, or read one from it. Correct the name, or take it out.`,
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
      toast.success(t`${branch} is deleted`);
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
      ? t`Update the branch from main first`
      : errors.length
        ? t`Fix the errors of the check first`
        : broken.length
          ? t`Fix the flow tests first`
          : !change.ahead
            ? t`Nothing to publish`
            : asked.missing && !unreviewed
              ? change.review.nameless
                ? t`Nobody can approve the branch as it is`
                : t`Somebody else has to approve it first`
              : undefined);

  const held = change.remote?.held ?? [];
  if (!change.files.length && !change.behind && !held.length) {
    return (
      <>
        <PageHeader title={t`Changes on ${branch}`} />
        <EmptyState
          icon={GitCompareArrowsIcon}
          title={t`No changes yet`}
          action={
            <Button asChild>
              <Link to="/projects/$project" params={{ project }} search={{ env }}>
                <Trans>Open the flow</Trans>
              </Link>
            </Button>
          }
        >
          <Trans>Saved edits of this branch show up here, with the plan that publishing them causes in prod.</Trans>
        </EmptyState>
        <History />
      </>
    );
  }
  return (
    <>
      <PageHeader
        title={
          <Trans>
            Publish <Name>{branch}</Name>
          </Trans>
        }
        badges={
          <>
            <StatusBadge tone="info">
              <Trans>
                <Plural value={change.ahead} one="# commit" other="# commits" /> ahead
              </Trans>
            </StatusBadge>
            {change.behind > 0 && (
              <StatusBadge tone="warning">
                <Trans>{change.behind} behind</Trans>
              </StatusBadge>
            )}
          </>
        }
        description={t`Merges this branch into main. The prod environment follows main.`}
        actions={
          <>
            {change.remote?.pull_request_url && (
              <Button variant="outline" asChild>
                <a href={change.remote.pull_request_url} target="_blank" rel="noreferrer">
                  <GitPullRequestIcon /> <Trans>Open a pull request</Trans>
                </a>
              </Button>
            )}
            <Button variant="outline" onClick={() => setDeleting(true)}>
              <Trash2Icon /> <Trans>Delete branch</Trans>
            </Button>
          </>
        }
      />
      {held.map((item) => (
        <RemoteNote
          key={item.source}
          held={item}
          blocked={allowed("flow:write")}
          pending={update.isPending}
          onMerge={() => update.mutate({ path, body: { branch, source: item.source } })}
        />
      ))}
      {held
        .filter((item) => Object.keys(item.conflicts).length > 0)
        .map((item) => (
          <Conflicts
            key={item.source}
            conflicts={item.conflicts}
            pending={update.isPending}
            onResolve={(resolutions) => update.mutate({ path, body: { branch, source: item.source, resolutions } })}
          />
        ))}
      {change.remote?.check_error && (
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>
            <Trans>The pull request does not show the check</Trans>
          </AlertTitle>
          <AlertDescription>{change.remote.check_error}</AlertDescription>
        </Alert>
      )}
      {change.behind > 0 && (
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>
            <Trans>
              main has <Plural value={change.behind} one="# newer commit" other="# newer commits" />
            </Trans>
          </AlertTitle>
          <AlertDescription>
            {conflicts.length
              ? t`Both sides changed the same lines. Resolve them below, then update.`
              : t`Bring them into the branch, so that the check sees what prod will get.`}
            {!conflicts.length && (
              <ActionButton
                size="sm"
                variant="outline"
                className="mt-2"
                blocked={allowed("flow:write")}
                disabled={update.isPending}
                onClick={() => update.mutate({ path, body: { branch } })}
              >
                <Trans>Update from main</Trans>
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
                <CardTitle>
                  <Trans>What changes</Trans>
                </CardTitle>
                <CardDescription>
                  <Trans>
                    {counted(change.nodes)} in <Plural value={change.files.length} one="# file" other="# files" />
                  </Trans>
                </CardDescription>
                <CardAction>
                  <TabsList>
                    <TabsTrigger value="files">
                      <Trans>Text</Trans>
                    </TabsTrigger>
                    <TabsTrigger value="graph">
                      <Trans>Graph</Trans>
                    </TabsTrigger>
                    <TabsTrigger value="commits">
                      <Trans>Commits</Trans>
                    </TabsTrigger>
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
                        title={node.role === "dataset" ? t`Dataset, ${node.type}` : t`Transform, ${node.type}`}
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
                          {word(node.status)}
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
              <CardTitle>
                <Trans>Describe it</Trans>
              </CardTitle>
              <CardDescription>
                <Trans>The title becomes the message of the merge.</Trans>
              </CardDescription>
            </CardHeader>
            <CardContent className="px-5">
              <FieldGroup className="gap-4">
                <form.AppField name="title">
                  {(field) => (
                    <field.TextField id="mr-title" label={t`Title`} onBlur={keep} placeholder={t`Publish ${branch}`} />
                  )}
                </form.AppField>
                <form.AppField name="about">
                  {(field) => (
                    <field.TextAreaField
                      id="mr-about"
                      label={t`Description`}
                      onBlur={keep}
                      placeholder={t`Why, and what to look at`}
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
              <CardTitle>
                <Trans>Before publishing</Trans>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 px-5">
              <Gate
                state={check.isError ? "bad" : !check.data ? "open" : errors.length ? "bad" : "good"}
                title={
                  check.isError
                    ? t`The check did not run`
                    : !check.data
                      ? t`Checking…`
                      : errors.length
                        ? plural(errors.length, { one: "# problem", other: "# problems" })
                        : t`Check passed`
                }
              >
                {check.isError
                  ? errorText(check.error)
                  : (errors[0]?.message ??
                    (check.data
                      ? t`${plural(Object.keys(check.data.schemas).length, { one: "# schema", other: "# schemas" })} derived. It runs again with the connections of prod.`
                      : ""))}
              </Gate>
              <Gate
                state={tests.isError ? "bad" : !tests.data ? "open" : broken.length ? "bad" : "good"}
                title={
                  tests.isError
                    ? t`The flow tests did not run`
                    : !tests.data
                      ? mayTest
                        ? t`Testing…`
                        : t`Flow tests were not run`
                      : !tests.data.tests.length
                        ? t`No flow tests`
                        : broken.length
                          ? t`${broken.length} of ${tests.data.tests.length} flow tests fail`
                          : t`${plural(tests.data.tests.length, { one: "# flow test", other: "# flow tests" })} passed`
                }
              >
                {tests.isError
                  ? errorText(tests.error)
                  : broken[0]
                    ? `${broken[0].transform ? t`${broken[0].name}, on ${broken[0].transform}` : broken[0].name}: ${broken[0].message.split("\n")[0]}`
                    : ""}
              </Gate>
              <ColumnsGate {...impact} />
              <ContractGate asked={asked} error={contract.error} />
              <SentGate sent={reportsSent(change.files)} />
              <SharedGate shared={newlyShared(change.files)} />
              <Gate
                state={change.behind ? "bad" : "good"}
                title={change.behind ? t`Behind main` : t`Up to date with main`}
              />
            </CardContent>
          </Card>
          <ReviewCard change={change} asked={asked} />
          <Card className="gap-4 py-5">
            <CardHeader className="px-5">
              <CardTitle>
                <Trans>
                  Plan for <Name>prod</Name>
                </Trans>
              </CardTitle>
              <CardDescription>
                <Trans>What the next build of prod does after the merge</Trans>
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 px-5 text-sm">
              {plan.error ? (
                <p className="text-destructive-ink">{errorText(plan.error)}</p>
              ) : !plan.data ? (
                <p className="text-muted-foreground">
                  {prod("run:read") ?? (change.behind ? t`It shows once the branch is up to date.` : t`Planning…`)}
                </p>
              ) : (
                <>
                  <PlanLine label={t`Builds`} data={next.builds} />
                  <PlanLine
                    label={t`Takes from the branch`}
                    data={next.taken}
                    hint={t`Built already with the same fingerprint, so nothing is computed again`}
                  />
                  <PlanLine
                    label={t`Has already`}
                    data={next.there}
                    hint={t`Built before with the same fingerprint, so nothing is computed again`}
                  />
                  <PlanLine label={t`Stays as it is`} data={next.stays} />
                  <PlanLine label={t`Keeps`} data={next.keeps} />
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
                    <Trans>Build prod right after publishing</Trans>
                  </Label>
                )}
              </form.Field>
              {asked.missing && !instance("instance:admin") && (
                <Label className="items-start leading-snug font-normal">
                  <Checkbox checked={unreviewed} onCheckedChange={(on) => setAlone(on === true ? change.head : "")} />
                  <span>
                    <Trans>
                      Publish without a review
                      <span className="block text-muted-foreground">
                        You may, as an administrator. The audit log says that you did.
                      </span>
                    </Trans>
                  </span>
                </Label>
              )}
              <ActionButton
                className="w-full"
                blocked={blocked}
                disabled={publish.isPending}
                onClick={() => setConfirming(true)}
              >
                {publish.isPending ? t`Checking and merging…` : t`Publish to prod`}
              </ActionButton>
            </CardContent>
          </Card>
        </div>
      </div>
      <Confirm
        open={confirming}
        onOpenChange={setConfirming}
        title={t`Publish ${branch} to prod?`}
        description={[
          t`What changes in main: ${counted(change.nodes)}.`,
          build
            ? plural(next.builds.length, { one: "prod then builds # dataset.", other: "prod then builds # datasets." })
            : t`prod changes with its next build.`,
        ].join(" ")}
        action={t`Publish`}
        onConfirm={() => void form.handleSubmit().catch(failed)}
      />
      <Confirm
        open={deleting}
        onOpenChange={setDeleting}
        title={t`Delete ${branch}?`}
        description={t`Its ${plural(change.ahead, { one: "# unpublished commit", other: "# unpublished commits" })} and its environment are gone for good. Snapshots that nothing else uses are collected later.`}
        action={t`Delete branch`}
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
      <Gate state="open" title={t`Columns were not compared`}>
        {blocked ? t`${blocked} in prod` : errorText(error)}
      </Gate>
    );
  if (!impact) return <Gate state="open" title={t`Comparing the columns with prod…`} />;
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
        title={plural(losses.length, { one: "# column goes away or changes", other: "# columns go away or change" })}
      >
        {still.size > 0 &&
          plural(still.size, { one: "# reader may still count on this", other: "# readers may still count on this" })}
      </Gate>
    );
  return (
    <Gate state={unknown.length ? "open" : "good"} title={t`No column goes away`}>
      {unknown.length > 0 &&
        t`As far as is known: ${plural(unknown.length, { one: "# dataset", other: "# datasets" })} could not be compared`}
    </Gate>
  );
}

/** Whether a certified dataset loses something, which takes a second person. It is there only if there is a reason. */
function ContractGate({ asked: { because, missing }, error }: { asked: Asked; error: unknown }) {
  if (error)
    return (
      <Gate state="open" title={t`What others count on was not checked`}>
        {errorText(error)}
      </Gate>
    );
  if (!because.length) return null;
  return (
    <Gate state={missing ? "bad" : "good"} title={missing ? t`Needs an approval` : t`Approved by somebody else`}>
      {because.length > 1
        ? t`Others count on it: ${because[0] ?? ""}, and ${because.length - 1} more`
        : t`Others count on it: ${because[0] ?? ""}`}
    </Gate>
  );
}

/** Whether the numbers of a report go to somebody new. Whoever publishes the branch decides that they do. */
const SentGate = ({ sent }: { sent: Sent[] }) =>
  sent.length > 0 && (
    <Gate
      state="warn"
      title={plural(sent.length, { one: "Sends a report by e-mail", other: "Sends # reports by e-mail" })}
    >
      {sent.map(({ title, to }) => `${t`${title} goes to ${to.join(", ")}.`} `).join("")}
      <Trans>Whoever gets it sees the numbers.</Trans>
    </Gate>
  );

/** Whether other projects get to read something new. Whoever publishes the branch decides that they may. */
const SharedGate = ({ shared }: { shared: Shared[] }) =>
  shared.length > 0 && (
    <Gate
      state="warn"
      title={t`Shares ${plural(shared.length, { one: "# dataset", other: "# datasets" })} with other projects`}
    >
      {shared.map(({ dataset, projects }) => `${t`${dataset} with ${projects.join(", ")}.`} `).join("")}
      <Trans>
        Whoever can build there gets to see all of its rows, once prod is built as the files say now. Rows from before
        stay here.
      </Trans>
    </Gate>
  );

/** One action of the plan, with the datasets it is taken on. */
const PlanLine = ({ label, data, hint }: { label: string; data: string[]; hint?: string }) =>
  data.length > 0 && (
    <div>
      <div className="flex justify-between">
        <span className="text-muted-foreground">{label}</span>
        <span className="tabular-nums">{plural(data.length, { one: "# dataset", other: "# datasets" })}</span>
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
        <CardTitle>
          <Trans>
            Resolve <Plural value={Object.keys(conflicts).length} one="# file" other="# files" />
          </Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            Keep what is right and remove the lines with &lt;&lt;&lt;&lt;&lt;&lt;&lt;, ======= and
            &gt;&gt;&gt;&gt;&gt;&gt;&gt;.
          </Trans>
        </CardDescription>
        <CardAction>
          <Button size="sm" disabled={open || pending} onClick={() => onResolve(texts)}>
            <Trans>Update with this</Trans>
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
      detail: node.role === "dataset" ? word(node.kind || "table") : node.type,
      state: state ? word(state) : t`unchanged`,
      tone: state ? TONE[state] : "neutral",
      reason: state ? t`${capital(word(state))} on ${branch}` : t`The same as on main`,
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
      toast.success(t`The commit is reverted with a new one`);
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
                  <RotateCcwIcon /> <Trans>Revert</Trans>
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
      <CardTitle>
        <Trans>History</Trans>
      </CardTitle>
    </CardHeader>
    <CardContent className="px-5">
      <Commits />
    </CardContent>
  </Card>
);
