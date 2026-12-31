import { plural, t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import {
  ClockIcon,
  CopyPlusIcon,
  FolderKanbanIcon,
  LayoutGridIcon,
  ListIcon,
  PlusIcon,
  SearchIcon,
  StarIcon,
} from "lucide-react";
import { useEffect, useState } from "react";

import { RunBadge } from "@/entities/run";
import { useInstanceAllowed, useSession } from "@/entities/session";
import { ProjectCopy } from "@/features/project-copy";
import { projectListOptions, type ProjectRow } from "@/shared/api";
import {
  ActionButton,
  Ago,
  EmptyState,
  IconButton,
  Loaded,
  MarkdownLine,
  Page,
  PageHeader,
  popAt,
  StatusBadge,
} from "@/shared/kit";
import { useStored } from "@/shared/lib/storage";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@datenstrecke/ui/components/input-group";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";
import { ToggleGroup, ToggleGroupItem } from "@datenstrecke/ui/components/toggle-group";

import { NewProject, type Way } from "./NewProject";
import { Welcome } from "./Welcome";

const Health = ({ project }: { project: ProjectRow }) => {
  const { last_run: run, failing_checks: failing, waiting } = project.health;
  return (
    <div className="flex flex-wrap gap-1.5">
      {project.demo && (
        <StatusBadge tone="info">
          <Trans>Demo</Trans>
        </StatusBadge>
      )}
      {run ? (
        <RunBadge status={run.status} waiting={waiting > 0} />
      ) : (
        <StatusBadge tone="neutral">
          <Trans>No runs yet</Trans>
        </StatusBadge>
      )}
      {failing > 0 && (
        <StatusBadge tone="destructive">
          {plural(failing, { one: "# failing check", other: "# failing checks" })}
        </StatusBadge>
      )}
      {waiting > 0 && (
        <StatusBadge tone="warning">{plural(waiting, { one: "# approval", other: "# approvals" })}</StatusBadge>
      )}
    </div>
  );
};

const LastRun = ({ project }: { project: ProjectRow }) =>
  project.health.last_run ? (
    <>
      {project.health.last_run.trigger ? (
        <Trans>
          prod ran <Ago at={project.health.last_run.created_at} /> by {project.health.last_run.trigger}
        </Trans>
      ) : (
        <Trans>
          prod ran <Ago at={project.health.last_run.created_at} />
        </Trans>
      )}
    </>
  ) : (
    <>
      <Trans>Created</Trans> <Ago at={project.created_at} />
    </>
  );

export function ProjectListPage() {
  const projects = useQuery({ ...projectListOptions(), refetchInterval: 15_000 });
  const allowed = useInstanceAllowed();
  const { data: session } = useSession();
  // The guide leads here with the dialog open.
  const { new: asked = false } = useSearch({ from: "/_app/" });
  const navigate = useNavigate({ from: "/" });
  const [way, setWay] = useState<Way | null>(asked ? "empty" : null);
  const [start, setStart] = useState<Way>(way ?? "git");
  const open = (from: Way) => {
    setStart(from);
    setWay(from);
  };
  useEffect(() => {
    if (!asked) return;
    open("empty");
    void navigate({ search: {}, replace: true });
  }, [asked, navigate]);
  const [copying, setCopying] = useState<ProjectRow | null>(null);
  const [search, setSearch] = useState("");
  const [view, setView] = useStored<"grid" | "list">("projects-view", "grid");
  const [stars, setStars] = useStored<string[]>("projects-starred", []);
  const star = (slug: string) =>
    setStars(stars.includes(slug) ? stars.filter((item) => item !== slug) : [...stars, slug]);
  const create = (
    <ActionButton blocked={allowed("project:create")} onClick={() => open("git")}>
      <PlusIcon /> <Trans>New project</Trans>
    </ActionButton>
  );
  const Star = ({ slug, className }: { slug: string; className?: string }) => (
    <IconButton
      label={stars.includes(slug) ? t`Remove from favourites` : t`Add to favourites`}
      className={cn("relative z-10", className)}
      onClick={(event) => {
        event.preventDefault();
        star(slug);
      }}
    >
      <StarIcon className={cn(stars.includes(slug) ? "fill-main" : "text-muted-foreground")} />
    </IconButton>
  );
  const Copy = ({ project, className }: { project: ProjectRow; className?: string }) => (
    <IconButton
      label={t`Copy ${project.slug}`}
      blocked={allowed("project:create")}
      className={cn("relative z-10 text-muted-foreground", className)}
      onClick={(event) => {
        event.preventDefault();
        setCopying(project);
      }}
    >
      <CopyPlusIcon />
    </IconButton>
  );
  const dialog = (
    <NewProject key={start} start={start} open={way !== null} onOpenChange={(stays) => !stays && setWay(null)} />
  );
  if (projects.data?.projects.length === 0 && !allowed("project:create")) {
    return (
      <>
        <Welcome onNew={open} />
        {dialog}
      </>
    );
  }
  return (
    <Page>
      <PageHeader
        title={t`Projects`}
        description={t`Each project is a git repository of flows, steps and notebooks.`}
        actions={create}
      />
      <Loaded query={projects}>
        {({ projects: all }) => {
          if (!all.length) {
            return (
              <EmptyState icon={FolderKanbanIcon} title={t`No access yet`}>
                <Trans>
                  Ask an administrator to add {session?.user?.email || "you"} to a project, or to give you the role
                  project-creator. This page then shows what you can open.
                </Trans>
              </EmptyState>
            );
          }
          const typed = search.toLowerCase();
          // By age, so that a project keeps its colour when others are found, starred or created.
          const age = all.toSorted((a, b) => a.created_at.localeCompare(b.created_at)).map(({ slug }) => slug);
          const several = new Set(all.map(({ organization }) => organization)).size > 1;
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
                    placeholder={t`Search projects…`}
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    aria-label={t`Search projects`}
                  />
                </InputGroup>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  className="ml-auto"
                  value={view}
                  onValueChange={(value) => value && setView(value as "grid" | "list")}
                >
                  <ToggleGroupItem value="grid" aria-label={t`Cards`}>
                    <LayoutGridIcon />
                  </ToggleGroupItem>
                  <ToggleGroupItem value="list" aria-label={t`List`}>
                    <ListIcon />
                  </ToggleGroupItem>
                </ToggleGroup>
              </div>
              {!shown.length && (
                <p className="py-12 text-center text-sm text-muted-foreground">
                  <Trans>No project matches “{search}”</Trans>
                </p>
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
                              to="/projects/$project/overview"
                              params={{ project: project.slug }}
                              search={{}}
                              className="after:absolute after:inset-0"
                            >
                              {project.slug}
                            </Link>
                          </CardTitle>
                          {/* As tall as the title, with the star itself at the edge of the text below. */}
                          <span className="-my-1 -mr-2 flex shrink-0">
                            <Copy project={project} />
                            <Star slug={project.slug} />
                          </span>
                        </div>
                        <CardDescription className="line-clamp-2 min-h-10">
                          <MarkdownLine text={project.description || t`No description`} />
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-4 px-5 py-4">
                        <Health project={project} />
                        <p className="flex items-center gap-1.5 border-t border-border/20 pt-3 text-xs text-muted-foreground">
                          <ClockIcon className="size-3.5" />
                          <span>
                            <LastRun project={project} />
                          </span>
                          {several && <span className="ml-auto truncate">{project.organization}</span>}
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
                        <TableHead>
                          <Trans>Project</Trans>
                        </TableHead>
                        <TableHead>prod</TableHead>
                        <TableHead>
                          <Trans>Last run</Trans>
                        </TableHead>
                        <TableHead className="w-20" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {shown.map((project) => (
                        <TableRow key={project.slug} className="h-14">
                          <TableCell className="max-w-md">
                            <Link
                              to="/projects/$project/overview"
                              params={{ project: project.slug }}
                              search={{}}
                              className="font-mono text-[0.8125rem] font-bold hover:underline"
                            >
                              {project.slug}
                            </Link>
                            <div className="truncate text-xs text-muted-foreground">
                              <MarkdownLine text={project.description} />
                            </div>
                          </TableCell>
                          <TableCell>
                            <Health project={project} />
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            <LastRun project={project} />
                          </TableCell>
                          <TableCell className="text-right whitespace-nowrap">
                            <Copy project={project} />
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
      {dialog}
      <ProjectCopy source={copying} onClose={() => setCopying(null)} />
    </Page>
  );
}
