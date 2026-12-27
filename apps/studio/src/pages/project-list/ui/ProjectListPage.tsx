import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { cn } from "cn";
import { ClockIcon, FolderKanbanIcon, LayoutGridIcon, ListIcon, PlusIcon, SearchIcon, StarIcon } from "lucide-react";
import { useState } from "react";

import { RunBadge } from "@/entities/run";
import { useInstanceAllowed } from "@/entities/session";
import { projectListOptions, type ProjectRow } from "@/shared/api";
import { ActionButton, Ago, EmptyState, IconButton, Loaded, Page, PageHeader, popAt, StatusBadge } from "@/shared/kit";
import { plural } from "@/shared/lib/format";
import { useStored } from "@/shared/lib/storage";

import { NewProject } from "./NewProject";

const Health = ({ project }: { project: ProjectRow }) => {
  const { last_run: run, failing_checks: failing, waiting } = project.health;
  return (
    <div className="flex flex-wrap gap-1.5">
      {run ? (
        <RunBadge status={run.status} waiting={waiting > 0} />
      ) : (
        <StatusBadge tone="neutral">No runs yet</StatusBadge>
      )}
      {failing > 0 && <StatusBadge tone="destructive">{plural(failing, "failing check")}</StatusBadge>}
      {waiting > 0 && <StatusBadge tone="warning">{plural(waiting, "approval")}</StatusBadge>}
    </div>
  );
};

const LastRun = ({ project }: { project: ProjectRow }) =>
  project.health.last_run ? (
    <>
      prod ran <Ago at={project.health.last_run.created_at} />
      {project.health.last_run.trigger && ` by ${project.health.last_run.trigger}`}
    </>
  ) : (
    <>
      Created <Ago at={project.created_at} />
    </>
  );

export function ProjectListPage() {
  const projects = useQuery({ ...projectListOptions(), refetchInterval: 15_000 });
  const allowed = useInstanceAllowed();
  const [creating, setCreating] = useState(false);
  const [search, setSearch] = useState("");
  const [view, setView] = useStored<"grid" | "list">("projects-view", "grid");
  const [stars, setStars] = useStored<string[]>("projects-starred", []);
  const star = (slug: string) =>
    setStars(stars.includes(slug) ? stars.filter((item) => item !== slug) : [...stars, slug]);
  const create = (
    <ActionButton blocked={allowed("project:create")} onClick={() => setCreating(true)}>
      <PlusIcon /> New project
    </ActionButton>
  );
  const Star = ({ slug, className }: { slug: string; className?: string }) => (
    <IconButton
      label={stars.includes(slug) ? "Remove from favourites" : "Add to favourites"}
      className={cn("relative z-10", className)}
      onClick={(event) => {
        event.preventDefault();
        star(slug);
      }}
    >
      <StarIcon className={cn(stars.includes(slug) ? "fill-main" : "text-muted-foreground")} />
    </IconButton>
  );
  return (
    <Page>
      <PageHeader
        title="Projects"
        description="Each project is a git repository of flows, steps and notebooks."
        actions={create}
      />
      <Loaded query={projects}>
        {({ projects: all }) => {
          if (!all.length && allowed("project:create")) {
            return (
              <EmptyState icon={FolderKanbanIcon} title="No access yet">
                Ask an administrator to add you to a project.
              </EmptyState>
            );
          }
          if (!all.length) {
            return (
              <EmptyState icon={FolderKanbanIcon} title="No projects yet" action={create}>
                Start with the churn example. It trains a model on demo data, and every part of it can be changed.
              </EmptyState>
            );
          }
          const typed = search.toLowerCase();
          // By age, so that a project keeps its colour when others are found, starred or created.
          const age = all.toSorted((a, b) => a.created_at.localeCompare(b.created_at)).map(({ slug }) => slug);
          const shown = all
            .filter((project) => `${project.slug} ${project.description}`.toLowerCase().includes(typed))
            .toSorted((a, b) => Number(stars.includes(b.slug)) - Number(stars.includes(a.slug)));
          return (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <InputGroup className="max-w-sm">
                  <InputGroupAddon>
                    <SearchIcon />
                  </InputGroupAddon>
                  <InputGroupInput
                    placeholder="Search projects…"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    aria-label="Search projects"
                  />
                </InputGroup>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  className="ml-auto"
                  value={view}
                  onValueChange={(value) => value && setView(value as "grid" | "list")}
                >
                  <ToggleGroupItem value="grid" aria-label="Cards">
                    <LayoutGridIcon />
                  </ToggleGroupItem>
                  <ToggleGroupItem value="list" aria-label="List">
                    <ListIcon />
                  </ToggleGroupItem>
                </ToggleGroup>
              </div>
              {!shown.length && (
                <p className="py-12 text-center text-sm text-muted-foreground">No project matches “{search}”</p>
              )}
              {view === "grid" ? (
                <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                  {shown.map((project) => (
                    <Card
                      key={project.slug}
                      className="relative gap-0 overflow-hidden py-0 transition-[translate,box-shadow] hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-xl"
                    >
                      <CardHeader
                        className={cn(
                          "on-bright border-b px-5 pt-5 [.border-b]:pb-3",
                          popAt(age.indexOf(project.slug)),
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <CardTitle className="truncate font-mono text-base">
                            <Link
                              to="/projects/$project"
                              params={{ project: project.slug }}
                              search={{}}
                              className="after:absolute after:inset-0"
                            >
                              {project.slug}
                            </Link>
                          </CardTitle>
                          {/* As tall as the title, with the star itself at the edge of the text below. */}
                          <Star slug={project.slug} className="-my-1 -mr-2" />
                        </div>
                        <CardDescription className="line-clamp-2 min-h-10">
                          {project.description || "No description"}
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-4 px-5 py-4">
                        <Health project={project} />
                        <p className="flex items-center gap-1.5 border-t border-border/20 pt-3 text-xs text-muted-foreground">
                          <ClockIcon className="size-3.5" />
                          <span>
                            <LastRun project={project} />
                          </span>
                        </p>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              ) : (
                <Card className="overflow-hidden py-0">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Project</TableHead>
                        <TableHead>prod</TableHead>
                        <TableHead>Last run</TableHead>
                        <TableHead className="w-12" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {shown.map((project) => (
                        <TableRow key={project.slug} className="h-14">
                          <TableCell className="max-w-md">
                            <Link
                              to="/projects/$project"
                              params={{ project: project.slug }}
                              search={{}}
                              className="font-mono text-[13px] font-bold hover:underline"
                            >
                              {project.slug}
                            </Link>
                            <div className="truncate text-xs text-muted-foreground">{project.description}</div>
                          </TableCell>
                          <TableCell>
                            <Health project={project} />
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            <LastRun project={project} />
                          </TableCell>
                          <TableCell>
                            <Star slug={project.slug} />
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </Card>
              )}
            </>
          );
        }}
      </Loaded>
      <NewProject open={creating} onOpenChange={setCreating} />
    </Page>
  );
}
