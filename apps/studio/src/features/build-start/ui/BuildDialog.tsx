import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { ChevronRightIcon, PlayIcon, TriangleAlertIcon } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { changedFiles, fileParse, MANIFEST, NodeTile, type Param, paramsOf, useFlowDocument } from "@/entities/flow";
import { isRead, reasonText, stepEffect } from "@/entities/run";
import {
  errorText,
  fileGetOptions,
  planCreate,
  type PlanStep,
  runCreateMutation,
  runListQueryKey,
  runOwnListQueryKey,
} from "@/shared/api";
import { useAppForm, useStore } from "@/shared/form";
import { word } from "@/shared/i18n";
import { ActionButton, Code, Loading, Name } from "@/shared/kit";
import { duration } from "@/shared/lib/format";
import { capital, textOf } from "@/shared/lib/text";
import { Alert, AlertDescription } from "@datenstrecke/ui/components/alert";
import { Badge } from "@datenstrecke/ui/components/badge";
import { Button } from "@datenstrecke/ui/components/button";
import { Checkbox } from "@datenstrecke/ui/components/checkbox";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@datenstrecke/ui/components/collapsible";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Field, FieldGroup, FieldLabel } from "@datenstrecke/ui/components/field";
import { Label } from "@datenstrecke/ui/components/label";
import { Switch } from "@datenstrecke/ui/components/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import { type BuildRequest, valuesFit } from "../model/request";

/** Why the engine keeps a step that only waits to be asked for, in its words. */
const ON_REQUEST = "rebuilt only on request";

/** How an expression names it. In a text of its own, it would be read as a place for a value. */
const RUN_DATE = "${run.date}";

const summary = (steps: PlanStep[]) => {
  const number = (action: string) => steps.filter((step) => step.action === action).length;
  const parts = [
    plural(number("build"), { one: "# step runs", other: "# steps run" }),
    number("reuse") ? t`${number("reuse")} reused` : "",
    number("keep") ? t`${number("keep")} kept` : "",
  ];
  return parts.filter(Boolean).join(", ");
};

/** Parameters that were left empty keep their value. One that is gone since the dialog opened has no field any more. */
const filled = (given: Record<string, string>, params: Record<string, Param>) =>
  Object.fromEntries(Object.entries(given).filter(([name, value]) => value !== "" && name in params));

/** The plan is always shown before a build. Each line is a step with what it writes, and has a reason. */
export function BuildDialog({ request, onClose }: { request: BuildRequest | null; onClose: () => void }) {
  const { path, branch } = useEnvironment();
  const manifest = useQuery({
    ...fileGetOptions({ path: { ...path, path: MANIFEST }, query: { ref: branch } }),
    enabled: request !== null,
  });
  const params = useMemo(() => paramsOf(fileParse(manifest.data?.content ?? "").value), [manifest.data]);
  // The values of an earlier run fill the form at once, and only the manifest says which of them still fit.
  const ready = manifest.isFetched || !Object.keys(request?.settings?.params ?? {}).length;
  return (
    <Dialog open={request !== null && ready} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-2xl">
        {request && ready && <Plan request={request} params={params} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

type PlanProps = { request: BuildRequest; params: Record<string, Param>; onClose: () => void };

function Plan({ request, params, onClose }: PlanProps) {
  const { path, query, env, branch, project, allowed } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const { key, base, files } = useFlowDocument();
  const unsaved = key === `${project}@${branch}` && changedFiles(base, files).length > 0;

  const { fitting, left } = valuesFit(params, request.settings?.params);
  const start = useMutation({
    ...runCreateMutation(),
    onSuccess: async (run) => {
      void client.invalidateQueries({ queryKey: runOwnListQueryKey() });
      await client.invalidateQueries({ queryKey: runListQueryKey({ path, query }) });
      onClose();
      toast.success(t`The build has started`, {
        action: {
          label: t`Open run`,
          onClick: () =>
            void navigate({ to: "/projects/$project/runs/$run", params: { project, run: run.id }, search: { env } }),
        },
      });
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const form = useAppForm({
    defaultValues: {
      force: request.settings?.force ?? false,
      day: request.settings?.day ?? "",
      given: fitting,
      include: [] as string[],
    },
    onSubmit: ({ value: { force, day, given, include } }) =>
      start.mutate({
        path,
        query,
        body: { targets: request.targets, include, force, params: filled(given, params), run_date: day || null },
      }),
  });
  // Every change is planned again at once, before anything is submitted.
  const { force, day, given, include } = useStore(form.store, (state) => state.values);
  const set = filled(given, params);

  // Kept steps that are ticked become targets. Without targets, the plan first says what "everything" is.
  const [everything, setEverything] = useState<string[]>([]);
  const targets = include.length
    ? [...(request.targets.length ? request.targets : everything), ...include]
    : request.targets;
  const plan = useQuery({
    queryKey: ["plan", project, env, targets, force, day, set],
    queryFn: async ({ signal }) => {
      const { data } = await planCreate({
        path,
        query,
        body: { targets, force, params: set, run_date: day || null },
        signal,
        throwOnError: true,
      });
      if (!request.targets.length && !include.length) setEverything(data.targets);
      return data;
    },
    staleTime: 0,
    gcTime: 0,
    retry: false,
    placeholderData: (previous) => previous,
  });

  const steps = plan.data?.steps ?? [];
  const shown = steps.filter((step) => step.action !== "inline");
  // A disabled step is kept as well, but it does not run however it is asked.
  const waiting = shown.filter((step) => step.action === "keep" && step.reason === ON_REQUEST);
  const kept = [...new Set([...waiting.map((step) => step.node), ...include])];
  const work = steps.filter((step) => !step.settled);
  const usual = work.reduce((sum, step) => sum + (step.usual_duration ?? 0), 0);
  const blocked = allowed("flow:run") ?? allowed("connection:use");
  return (
    <>
      <DialogHeader>
        <DialogTitle>
          <Trans>
            Plan for <Name>{env}</Name>
          </Trans>
        </DialogTitle>
        <DialogDescription>
          {request.title ?? (request.targets.length ? request.targets.join(", ") : t`Everything that is stale`)}
          {plan.data && `. ${summary(shown)}. ${t`Nothing runs until you start the build.`}`}
        </DialogDescription>
      </DialogHeader>
      {unsaved && (
        <Alert>
          <TriangleAlertIcon />
          <AlertDescription>
            <Trans>Unsaved changes are not part of a build. Save them first to build them.</Trans>
          </AlertDescription>
        </Alert>
      )}
      <div className="-mx-6 min-h-0 flex-1 overflow-auto px-6">
        {plan.error ? (
          <Alert variant="destructive">
            <TriangleAlertIcon />
            <AlertDescription>{errorText(plan.error)}</AlertDescription>
          </Alert>
        ) : !plan.data ? (
          <Loading rows={5} />
        ) : (
          <div className="overflow-hidden rounded-lg border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    <Trans>Step</Trans>
                  </TableHead>
                  <TableHead className="w-20">
                    <Trans>Action</Trans>
                  </TableHead>
                  <TableHead>
                    <Trans>Reason</Trans>
                  </TableHead>
                  <TableHead className="w-24 text-right">
                    <Trans>Usually</Trans>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shown.map((step) => (
                  <TableRow key={step.node} className={step.settled ? "text-muted-foreground" : ""}>
                    <TableCell>
                      <span className="flex items-center gap-2">
                        <NodeTile type={isRead(step) ? "table" : step.type} className="size-6" />
                        <span className="min-w-0">
                          <span className="block font-mono text-[0.8125rem]">{step.node}</span>
                          <span className="block text-xs whitespace-normal text-muted-foreground">
                            {stepEffect(step)}
                          </span>
                        </span>
                      </span>
                    </TableCell>
                    <TableCell>
                      <Badge variant={step.action === "build" ? "secondary" : "outline"} className="font-normal">
                        {capital(word(step.action))}
                      </Badge>
                    </TableCell>
                    <TableCell className="whitespace-normal">{reasonText(step.reason)}</TableCell>
                    <TableCell className="text-right tabular-nums">
                      {step.action === "build" ? duration(step.usual_duration) : ""}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
        {kept.length > 0 && (
          <div className="mt-4 space-y-2">
            {kept.map((node) => {
              const outputs = steps.find((step) => step.node === node)?.outputs ?? [];
              return (
                <Label key={node} className="font-normal">
                  <Checkbox
                    checked={include.includes(node)}
                    onCheckedChange={(on) =>
                      form.setFieldValue("include", on ? [...include, node] : include.filter((item) => item !== node))
                    }
                  />
                  <Trans>
                    Also run <span className="font-mono text-[0.8125rem]">{node}</span>
                  </Trans>
                  <span className="text-muted-foreground">
                    {outputs.length
                      ? t`which writes ${outputs.join(", ")} and otherwise runs only on request`
                      : t`which otherwise runs only on request`}
                  </span>
                </Label>
              );
            })}
          </div>
        )}
        {left.length > 0 && (
          <Alert className="mt-4">
            <TriangleAlertIcon />
            <AlertDescription>
              <Trans>The parameters have changed since that run, so these values are left out: {left.join(", ")}</Trans>
            </AlertDescription>
          </Alert>
        )}
        <Collapsible className="mt-4" defaultOpen={request.settings !== undefined}>
          <CollapsibleTrigger asChild>
            <Button
              variant="ghost"
              size="sm"
              className="-ml-2 text-muted-foreground [&[data-state=open]>svg]:rotate-90"
            >
              <ChevronRightIcon className="transition-transform" /> <Trans>Parameters, date and force</Trans>
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <FieldGroup className="gap-4 pt-3 pb-1">
              {Object.entries(params).map(([name, param]) => (
                <form.AppField key={name} name={`given.${name}`}>
                  {(field) => (
                    <field.TextField
                      id={`param-${name}`}
                      label={<span className="font-mono text-[0.8125rem]">{name}</span>}
                      description={
                        <>
                          {textOf(param.description)} {plan.data && t`Now ${textOf(plan.data.params[name])}.`}
                        </>
                      }
                      type={param.type === "date" ? "date" : "text"}
                      placeholder={textOf(plan.data?.params[name] ?? param.default)}
                    />
                  )}
                </form.AppField>
              ))}
              <form.AppField name="day">
                {(field) => (
                  <field.TextField
                    id="run-date"
                    label={t`Date of the run`}
                    description={
                      <Trans>
                        The value of <Code>{RUN_DATE}</Code>. Today when empty.
                      </Trans>
                    }
                    type="date"
                  />
                )}
              </form.AppField>
              <form.Field name="force">
                {(field) => (
                  <Field orientation="horizontal">
                    <Switch id="force" checked={field.state.value} onCheckedChange={field.handleChange} />
                    <FieldLabel htmlFor="force" className="font-normal">
                      <Trans>Build the targets even if they are current</Trans>
                    </FieldLabel>
                  </Field>
                )}
              </form.Field>
            </FieldGroup>
          </CollapsibleContent>
        </Collapsible>
      </div>
      <DialogFooter className="items-center">
        {usual > 0 && (
          <span className="mr-auto text-sm text-muted-foreground">
            <Trans>Usually about {duration(usual)} of work</Trans>
          </span>
        )}
        <Button variant="outline" onClick={onClose}>
          <Trans>Cancel</Trans>
        </Button>
        <ActionButton
          blocked={blocked}
          disabled={!plan.data || plan.isError || plan.isFetching || !work.length || start.isPending}
          onClick={() => void form.handleSubmit()}
        >
          <PlayIcon />{" "}
          {plan.data && !work.length
            ? t`Everything is current`
            : work.length
              ? plural(work.length, { one: "Build # step", other: "Build # steps" })
              : t`Build`}
        </ActionButton>
      </DialogFooter>
    </>
  );
}
