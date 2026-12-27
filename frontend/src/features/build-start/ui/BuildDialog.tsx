import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { ChevronRightIcon, PlayIcon, TriangleAlertIcon } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { changedFiles, fileParse, MANIFEST, NodeTile, useFlowDocument, type Value } from "@/entities/flow";
import { isRead, stepEffect } from "@/entities/run";
import { errorText, fileGetOptions, planCreate, type PlanStep, runCreateMutation, runListQueryKey } from "@/shared/api";
import { ActionButton, Loading } from "@/shared/kit";
import { duration, plural } from "@/shared/lib/format";
import { textOf } from "@/shared/lib/text";
import { Alert, AlertDescription } from "@/shared/ui/alert";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Checkbox } from "@/shared/ui/checkbox";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/shared/ui/collapsible";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { Switch } from "@/shared/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

/** `targets` are data nodes, transforms or flow files. Without any, everything that is stale is built. */
export type BuildRequest = { targets: string[]; title?: string };

const summary = (steps: PlanStep[]) => {
  const number = (action: string) => steps.filter((step) => step.action === action).length;
  const parts = [
    `${plural(number("build"), "step")} ${number("build") === 1 ? "runs" : "run"}`,
    number("reuse") ? `${number("reuse")} reused` : "",
    number("keep") ? `${number("keep")} kept` : "",
  ];
  return parts.filter(Boolean).join(", ");
};

/** The plan is always shown before a build. Each line is a step with what it writes, and has a reason. */
export function BuildDialog({ request, onClose }: { request: BuildRequest | null; onClose: () => void }) {
  return (
    <Dialog open={request !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-2xl">
        {request && <Plan request={request} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

function Plan({ request, onClose }: { request: BuildRequest; onClose: () => void }) {
  const { path, query, env, branch, project, allowed } = useEnvironment();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [force, setForce] = useState(false);
  const [day, setDay] = useState("");
  const [given, setGiven] = useState<Record<string, string>>({});
  const [include, setInclude] = useState<string[]>([]);
  const { key, base, files } = useFlowDocument();
  const unsaved = key === `${project}@${branch}` && changedFiles(base, files).length > 0;

  const manifest = useQuery(fileGetOptions({ path: { ...path, path: MANIFEST }, query: { ref: branch } }));
  const params = useMemo(
    () => Object.entries((fileParse(manifest.data?.content ?? "").value.params ?? {}) as Record<string, Value>),
    [manifest.data],
  );
  const set = Object.fromEntries(Object.entries(given).filter(([, value]) => value !== ""));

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
  const start = useMutation({
    ...runCreateMutation(),
    onSuccess: async (run) => {
      await client.invalidateQueries({ queryKey: runListQueryKey({ path, query }) });
      onClose();
      toast.success("The build has started", {
        action: {
          label: "Open run",
          onClick: () =>
            void navigate({ to: "/projects/$project/runs/$run", params: { project, run: run.id }, search: { env } }),
        },
      });
    },
    onError: (error) => toast.error(errorText(error)),
  });

  const steps = plan.data?.steps ?? [];
  const shown = steps.filter((step) => step.action !== "inline");
  const kept = [...new Set([...shown.filter((step) => step.action === "keep").map((step) => step.node), ...include])];
  const work = steps.filter((step) => !step.settled);
  const usual = work.reduce((sum, step) => sum + (step.usual_duration ?? 0), 0);
  const blocked = allowed("flow:run") ?? allowed("connection:use");
  return (
    <>
      <DialogHeader>
        <DialogTitle>
          Plan for <span className="font-mono">{env}</span>
        </DialogTitle>
        <DialogDescription>
          {request.title ?? (request.targets.length ? request.targets.join(", ") : "Everything that is stale")}
          {plan.data && `. ${summary(shown)}. Nothing runs until you start the build.`}
        </DialogDescription>
      </DialogHeader>
      {unsaved && (
        <Alert>
          <TriangleAlertIcon />
          <AlertDescription>Unsaved changes are not part of a build. Save them first to build them.</AlertDescription>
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
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Step</TableHead>
                  <TableHead className="w-20">Action</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead className="w-24 text-right">Usually</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shown.map((step) => (
                  <TableRow key={step.node} className={step.settled ? "text-muted-foreground" : ""}>
                    <TableCell>
                      <span className="flex items-center gap-2">
                        <NodeTile type={isRead(step) ? "dataset" : step.type} className="size-6" />
                        <span className="min-w-0">
                          <span className="block font-mono text-[13px]">{step.node}</span>
                          <span className="block text-xs whitespace-normal text-muted-foreground">
                            {stepEffect(step)}
                          </span>
                        </span>
                      </span>
                    </TableCell>
                    <TableCell>
                      <Badge variant={step.action === "build" ? "secondary" : "outline"} className="font-normal">
                        {step.action}
                      </Badge>
                    </TableCell>
                    <TableCell className="whitespace-normal">{step.reason}</TableCell>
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
                      setInclude(on ? [...include, node] : include.filter((item) => item !== node))
                    }
                  />
                  Also run <span className="font-mono text-[13px]">{node}</span>
                  <span className="text-muted-foreground">
                    which {outputs.length ? `writes ${outputs.join(", ")} and ` : ""}otherwise runs only on request
                  </span>
                </Label>
              );
            })}
          </div>
        )}
        <Collapsible className="mt-4">
          <CollapsibleTrigger asChild>
            <Button
              variant="ghost"
              size="sm"
              className="-ml-2 text-muted-foreground [&[data-state=open]>svg]:rotate-90"
            >
              <ChevronRightIcon className="transition-transform" /> Parameters, date and force
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <FieldGroup className="gap-4 pt-3 pb-1">
              {params.map(([name, param]) => (
                <Field key={name}>
                  <FieldLabel htmlFor={`param-${name}`} className="font-mono text-[13px]">
                    {name}
                  </FieldLabel>
                  <Input
                    id={`param-${name}`}
                    type={param.type === "date" ? "date" : "text"}
                    value={given[name] ?? ""}
                    placeholder={textOf(plan.data?.params[name] ?? param.default)}
                    onChange={(event) => setGiven({ ...given, [name]: event.target.value })}
                  />
                  <FieldDescription>
                    {textOf(param.description)} {plan.data && `Now ${textOf(plan.data.params[name])}.`}
                  </FieldDescription>
                </Field>
              ))}
              <Field>
                <FieldLabel htmlFor="run-date">Date of the run</FieldLabel>
                <Input id="run-date" type="date" value={day} onChange={(event) => setDay(event.target.value)} />
                <FieldDescription>
                  The value of <code>{"${run.date}"}</code>. Today when empty.
                </FieldDescription>
              </Field>
              <Field orientation="horizontal">
                <Switch id="force" checked={force} onCheckedChange={setForce} />
                <FieldLabel htmlFor="force" className="font-normal">
                  Build the targets even if they are current
                </FieldLabel>
              </Field>
            </FieldGroup>
          </CollapsibleContent>
        </Collapsible>
      </div>
      <DialogFooter className="items-center">
        {usual > 0 && (
          <span className="mr-auto text-sm text-muted-foreground">Usually about {duration(usual)} of work</span>
        )}
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <ActionButton
          blocked={blocked}
          disabled={!plan.data || plan.isError || plan.isFetching || !work.length || start.isPending}
          onClick={() =>
            start.mutate({
              path,
              query,
              body: { targets: request.targets, include, force, params: set, run_date: day || null },
            })
          }
        >
          <PlayIcon />{" "}
          {plan.data && !work.length
            ? "Everything is current"
            : `Build ${work.length ? plural(work.length, "step") : ""}`}
        </ActionButton>
      </DialogFooter>
    </>
  );
}
