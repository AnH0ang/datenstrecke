import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { cn } from "cn";
import { FileIcon, FlaskConicalIcon, GitBranchIcon, type LucideIcon } from "lucide-react";

import {
  branchCreate,
  errorText,
  organizationListOptions,
  projectCreateMutation,
  projectListQueryKey,
  type Template,
} from "@/shared/api";
import { every, Form, key as projectKey, required, url, useAppForm } from "@/shared/form";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@datenstrecke/ui/components/field";
import { RadioGroup, RadioGroupItem } from "@datenstrecke/ui/components/radio-group";

export type Way = "example" | "empty" | "git";
type Example = Exclude<Template, "empty">;

const WAYS: { key: Way; icon: LucideIcon; title: string; hint: string }[] = [
  { key: "git", icon: GitBranchIcon, title: t`Git repository`, hint: t`Import flows that already exist` },
  { key: "empty", icon: FileIcon, title: t`Empty`, hint: t`Start with an upload or a connection` },
  { key: "example", icon: FlaskConicalIcon, title: t`Example`, hint: t`Ready to build, with demo data` },
];

const EXAMPLES: { key: Example; title: string; hint: string }[] = [
  { key: "churn", title: t`Churn`, hint: t`Two flows with features, a model and scores. A good first project.` },
  { key: "bakery", title: t`Bakery`, hint: t`Three flows that forecast sales and revenue, and plan what to bake.` },
  { key: "bikeshare", title: t`Bike share`, hint: t`Seven flows and eight models that use every feature.` },
];

type Props = { open: boolean; onOpenChange: (open: boolean) => void; start?: Way };

/** `start` is what is selected at first. */
export function NewProject({ open, onOpenChange, start = "git" }: Props) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const { data } = useQuery(organizationListOptions());
  const places = data?.organizations.filter((item) => item.creates_projects) ?? [];
  const create = useMutation({
    ...projectCreateMutation(),
    onSuccess: async (project) => {
      await client.invalidateQueries({ queryKey: projectListQueryKey() });
      onOpenChange(false);
      // main is read-only, so a new project opens on a branch where work can start.
      const branch = "first-steps";
      await branchCreate({
        path: { project: project.slug },
        body: { name: branch, start: "main" },
        throwOnError: true,
      });
      void navigate({ to: "/projects/$project", params: { project: project.slug }, search: { env: branch } });
    },
  });
  const form = useAppForm({
    defaultValues: {
      way: start,
      example: "churn" as Example,
      slug: "",
      description: "",
      url: "",
      token: "",
      organization: "",
    },
    onSubmit: ({ value: { way, example, slug, description, url: remote, token, organization } }) =>
      create.mutate({
        body: {
          slug,
          // The server would take the first one by age, and the field shows the first one by name.
          organization: organization || (places[0]?.slug ?? ""),
          description,
          ...(way === "git"
            ? { remote_url: remote, remote_token: token }
            : { template: way === "example" ? example : way }),
        },
      }),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <Form form={form} className="grid gap-6">
          <DialogHeader>
            <DialogTitle>
              <Trans>New project</Trans>
            </DialogTitle>
            <DialogDescription>
              <Trans>A project is a git repository of flows, steps and notebooks.</Trans>
            </DialogDescription>
          </DialogHeader>
          <FieldGroup className="gap-5">
            <form.Field name="way">
              {(field) => (
                <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label={t`Start from`}>
                  {WAYS.map(({ key, icon: Icon, title, hint }) => (
                    <button
                      key={key}
                      type="button"
                      role="radio"
                      aria-checked={field.state.value === key}
                      onClick={() => field.handleChange(key)}
                      className={cn(
                        "flex flex-col items-start gap-1 rounded-lg border p-3 text-left text-sm",
                        field.state.value === key ? "on-main shadow-sm" : "bg-card hover:bg-accent",
                      )}
                    >
                      <Icon className="size-4 text-muted-foreground" />
                      <span className="block font-bold">{title}</span>
                      <span className="block text-xs text-muted-foreground">{hint}</span>
                    </button>
                  ))}
                </div>
              )}
            </form.Field>
            <form.Subscribe selector={(state) => state.values.way === "example"}>
              {(shown) =>
                shown && (
                  <form.Field name="example">
                    {(field) => (
                      <FieldSet>
                        <FieldLegend variant="label" className="font-bold">
                          <Trans>Which example</Trans>
                        </FieldLegend>
                        <RadioGroup
                          value={field.state.value}
                          onValueChange={(value) => field.handleChange(value as Example)}
                        >
                          {EXAMPLES.map(({ key, title, hint }) => (
                            <Field key={key} orientation="horizontal">
                              <RadioGroupItem id={`example-${key}`} value={key} />
                              <FieldContent>
                                <FieldLabel htmlFor={`example-${key}`}>{title}</FieldLabel>
                                <FieldDescription>{hint}</FieldDescription>
                              </FieldContent>
                            </Field>
                          ))}
                        </RadioGroup>
                      </FieldSet>
                    )}
                  </form.Field>
                )
              }
            </form.Subscribe>
            <form.Subscribe selector={(state) => state.values.example}>
              {(example) => (
                <form.AppField name="slug" validators={{ onSubmit: every(required, projectKey) }}>
                  {(field) => (
                    <field.TextField
                      id="slug"
                      label={t`Key`}
                      description={t`Lower-case letters, digits, - and _. It is part of every address and cannot change.`}
                      error={create.isError ? errorText(create.error) : undefined}
                      autoFocus
                      className="font-mono"
                      placeholder={example}
                    />
                  )}
                </form.AppField>
              )}
            </form.Subscribe>
            <form.Subscribe selector={(state) => state.values.way === "git"}>
              {(git) =>
                git ? (
                  <>
                    <form.AppField name="url" validators={{ onSubmit: every(required, url) }}>
                      {(field) => (
                        <field.TextField
                          id="url"
                          label={t`Repository address`}
                          type="url"
                          placeholder="https://github.com/acme/churn.git"
                        />
                      )}
                    </form.AppField>
                    <form.AppField name="token">
                      {(field) => (
                        <field.TextField
                          id="token"
                          label={t`Access token`}
                          description={t`Only for a private repository. It is stored encrypted and never shown again.`}
                          type="password"
                          autoComplete="off"
                        />
                      )}
                    </form.AppField>
                  </>
                ) : (
                  <form.AppField name="description">
                    {(field) => (
                      <field.TextField
                        id="description"
                        label={t`Description`}
                        placeholder={t`What the project is for`}
                      />
                    )}
                  </form.AppField>
                )
              }
            </form.Subscribe>
            {places.length > 1 && (
              <form.AppField name="organization">
                {(field) => (
                  <field.SelectField
                    id="organization"
                    label={t`Organization`}
                    fallback={places[0]?.slug}
                    options={places.map((item) => ({ value: item.slug, label: item.name }))}
                  />
                )}
              </form.AppField>
            )}
          </FieldGroup>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              <Trans>Cancel</Trans>
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? t`Creating…` : t`Create project`}
            </Button>
          </DialogFooter>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
