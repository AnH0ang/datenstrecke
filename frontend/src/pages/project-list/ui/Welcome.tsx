import { cn } from "cn";
import { FileIcon, GitBranchIcon, type LucideIcon, SparklesIcon } from "lucide-react";
import type { ReactNode } from "react";

import { useSession } from "@/entities/session";
import { useDemoOpen } from "@/features/guide";
import { Page, StatusBadge } from "@/shared/kit";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/shared/ui/card";
import { Spinner } from "@/shared/ui/spinner";

import type { Way } from "./NewProject";

type WayInProps = { icon: LucideIcon; title: string; badge?: ReactNode; children: ReactNode; action: ReactNode };

const WayIn = ({ icon: Icon, title, badge, children, action }: WayInProps) => (
  <Card className={cn("gap-3 py-5", badge && "border-main ring-1 ring-main")}>
    <CardHeader className="gap-3 px-5">
      <div className="flex items-center justify-between">
        <Icon className="size-6" />
        {badge}
      </div>
      <CardTitle>{title}</CardTitle>
    </CardHeader>
    <CardContent className="flex-1 px-5">
      <CardDescription>{children}</CardDescription>
    </CardContent>
    <CardFooter className="px-5 pt-1">{action}</CardFooter>
  </Card>
);

/** The first page of somebody who has no project yet: the ways to get one, the quickest first. */
export function Welcome({ onNew }: { onNew: (way: Way) => void }) {
  const { data: session } = useSession();
  const demo = useDemoOpen();
  const first = session?.user?.name.split(" ")[0] ?? "";
  // Somebody without a name is called by the address.
  const name = first.includes("@") ? "" : first;
  return (
    <Page className="max-w-5xl gap-8 md:pt-16">
      <div className="space-y-2 text-center">
        <h1 className="text-3xl font-extrabold tracking-tight">{name ? `Welcome, ${name}` : "Welcome"}</h1>
        <p className="text-muted-foreground">
          A project holds your flows, from raw data to a report or a model. How would you like to start?
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <WayIn
          icon={SparklesIcon}
          title="Explore the demo project"
          badge={<StatusBadge tone="info">Recommended</StatusBadge>}
          action={
            <Button className="w-full" disabled={demo.isPending} onClick={() => demo.mutate({})}>
              {demo.isPending && <Spinner />} {demo.isPending ? "Creating…" : "Open the demo"}
            </Button>
          }
        >
          Find out which customers are about to leave. It comes with data, a model, a report, and a guide through the
          features. It is yours, so change whatever you like.
        </WayIn>
        <WayIn
          icon={FileIcon}
          title="Use your own data"
          action={
            <Button variant="outline" className="w-full" onClick={() => onNew("empty")}>
              New project
            </Button>
          }
        >
          Start with an empty project. Drop a file on the canvas, or connect a database, a bucket or a web service.
        </WayIn>
        <WayIn
          icon={GitBranchIcon}
          title="Bring a repository"
          action={
            <Button variant="outline" className="w-full" onClick={() => onNew("git")}>
              Import from git
            </Button>
          }
        >
          Go on with a project that already exists. It stays in sync with GitHub, GitLab or any other git host.
        </WayIn>
      </div>
      <p className="text-center text-sm text-muted-foreground">
        Looking for something else?{" "}
        <Button variant="link" className="h-auto p-0" onClick={() => onNew("example")}>
          See all examples
        </Button>
      </p>
    </Page>
  );
}
