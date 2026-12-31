import { Pre } from "fumadocs-ui/components/codeblock";
import type { ReactNode } from "react";

import { DEMO } from "@/shared/config";
import { CodeBlock } from "@/shared/ui";

import { LINK, PageLink } from "./PageLink";

const STUDIO = `curl -fL https://github.com/AnH0ang/datenstrecke/releases/latest/download/docker-compose.local.yml |
  docker compose -f - up -d --wait`;
const COMMAND_LINE = `uvx datenstrecke init churn --template churn
cd churn && uv run datenstrecke build`;

function Way({
  title,
  needs,
  commands,
  children,
}: {
  title: string;
  needs: string;
  commands: string;
  children: ReactNode;
}) {
  return (
    <div className="min-w-0">
      <h3 className="text-2xl font-bold tracking-tight">{title}</h3>
      <p className="mt-2 text-muted-foreground">{needs}</p>
      <CodeBlock className="my-6 text-sm">
        <Pre className="px-4 pe-14">
          <code>{commands}</code>
        </Pre>
      </CodeBlock>
      <p className="leading-relaxed text-pretty">{children}</p>
    </div>
  );
}

export function Start() {
  return (
    <section className="border-t paper [--grid:color-mix(in_oklab,var(--main)_18%,transparent)]">
      <div className="wrap py-24 sm:py-32">
        <h2 className="title">Start on your own computer</h2>
        <p className="mt-5 max-w-[60ch] text-lg leading-relaxed text-pretty">
          To look around before you install anything,{" "}
          <a href={DEMO} className={LINK}>
            try the demo
          </a>
          . Sign up, and open the demo project.
        </p>
        <div className="mt-12 grid grid-cols-1 gap-14 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:gap-14">
          <Way title="With the Studio" needs="You need Docker with Compose 5.3 or newer." commands={STUDIO}>
            Open <code className="font-mono text-[0.9em]">localhost:8080</code>, and sign in with{" "}
            <code className="font-mono text-[0.9em]">admin@example.com</code> and{" "}
            <code className="font-mono text-[0.9em]">datenstrecke</code>. The{" "}
            <PageLink page="quickstart">quickstart</PageLink> goes on from there.
          </Way>
          <Way title="With the command line" needs="You need uv. There is no server to start." commands={COMMAND_LINE}>
            This creates a project with demo data and builds it. The{" "}
            <PageLink page="quickstart-cli">quickstart on a laptop</PageLink> explains what happened.
          </Way>
        </div>
        <p className="mt-14 max-w-[60ch] text-lg leading-relaxed">
          For a server of your own, see <PageLink page="self-hosting/docker-compose">Docker Compose</PageLink> or{" "}
          <PageLink page="self-hosting/kubernetes">Kubernetes</PageLink>.
        </p>
      </div>
    </section>
  );
}
