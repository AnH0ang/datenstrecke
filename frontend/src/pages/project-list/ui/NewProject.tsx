import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { cn } from "cn";
import { FileIcon, FlaskConicalIcon, GitBranchIcon, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { branchCreate, errorText, projectCreateMutation, projectListQueryKey, type Template } from "@/shared/api";
import { Button } from "@/shared/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { RadioGroup, RadioGroupItem } from "@/shared/ui/radio-group";

type Way = "example" | "empty" | "git";
type Example = Exclude<Template, "empty">;

const WAYS: { key: Way; icon: LucideIcon; title: string; hint: string }[] = [
  { key: "git", icon: GitBranchIcon, title: "Git repository", hint: "Import flows that already exist" },
  { key: "empty", icon: FileIcon, title: "Empty", hint: "Start with an upload or a connection" },
  { key: "example", icon: FlaskConicalIcon, title: "Example", hint: "Ready to build, with demo data" },
];

const EXAMPLES: { key: Example; title: string; hint: string }[] = [
  { key: "churn", title: "Churn", hint: "Two flows with features, a model and scores. A good first project." },
  { key: "bikeshare", title: "Bike share", hint: "Four flows and four models that use every feature." },
];

export function NewProject({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [way, setWay] = useState<Way>("git");
  const [example, setExample] = useState<Example>("churn");
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [url, setUrl] = useState("");
  const [token, setToken] = useState("");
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
      await navigate({ to: "/projects/$project", params: { project: project.slug }, search: { env: branch } });
    },
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <form
          className="grid gap-6"
          onSubmit={(event) => {
            event.preventDefault();
            create.mutate({
              body: {
                slug,
                description,
                ...(way === "git"
                  ? { remote_url: url, remote_token: token }
                  : { template: way === "example" ? example : way }),
              },
            });
          }}
        >
          <DialogHeader>
            <DialogTitle>New project</DialogTitle>
            <DialogDescription>A project is a git repository of flows, steps and notebooks.</DialogDescription>
          </DialogHeader>
          <FieldGroup className="gap-5">
            <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Start from">
              {WAYS.map(({ key, icon: Icon, title, hint }) => (
                <button
                  key={key}
                  type="button"
                  role="radio"
                  aria-checked={way === key}
                  onClick={() => setWay(key)}
                  className={cn(
                    "flex flex-col items-start gap-1 rounded-lg border p-3 text-left text-sm",
                    way === key ? "on-main shadow-sm" : "bg-card hover:bg-accent",
                  )}
                >
                  <Icon className="size-4 text-muted-foreground" />
                  <span className="block font-bold">{title}</span>
                  <span className="block text-xs text-muted-foreground">{hint}</span>
                </button>
              ))}
            </div>
            {way === "example" && (
              <FieldSet>
                <FieldLegend variant="label" className="font-bold">
                  Which example
                </FieldLegend>
                <RadioGroup value={example} onValueChange={(value) => setExample(value as Example)}>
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
            <Field data-invalid={create.isError}>
              <FieldLabel htmlFor="slug">Key</FieldLabel>
              <Input
                id="slug"
                required
                autoFocus
                pattern="[a-z][a-z0-9_\-]*"
                value={slug}
                onChange={(event) => setSlug(event.target.value)}
                className="font-mono"
                placeholder={example}
              />
              {create.isError ? (
                <FieldError>{errorText(create.error)}</FieldError>
              ) : (
                <FieldDescription>
                  Lower-case letters, digits, - and _. It is part of every address and cannot change.
                </FieldDescription>
              )}
            </Field>
            {way === "git" && (
              <>
                <Field>
                  <FieldLabel htmlFor="url">Repository address</FieldLabel>
                  <Input
                    id="url"
                    type="url"
                    required
                    value={url}
                    onChange={(event) => setUrl(event.target.value)}
                    placeholder="https://github.com/acme/churn.git"
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="token">Access token</FieldLabel>
                  <Input
                    id="token"
                    type="password"
                    autoComplete="off"
                    value={token}
                    onChange={(event) => setToken(event.target.value)}
                  />
                  <FieldDescription>
                    Only for a private repository. It is stored encrypted and never shown again.
                  </FieldDescription>
                </Field>
              </>
            )}
            {way !== "git" && (
              <Field>
                <FieldLabel htmlFor="description">Description</FieldLabel>
                <Input
                  id="description"
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="What the project is for"
                />
              </Field>
            )}
          </FieldGroup>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? "Creating…" : "Create project"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
