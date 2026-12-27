import { Heading } from "../components/Heading";
import { Terminal } from "../components/Terminal";
import { TextLink } from "../components/TextLink";
import { docs, REPOSITORY } from "../links";

const LAPTOP = `git clone ${REPOSITORY}.git
cd datenstrecke
uv run datenstrecke init ../churn --template churn
cd ../churn
uv run datenstrecke build`;

const SERVER = `git clone ${REPOSITORY}.git
cd datenstrecke
sh docker/env.sh
# set your host name and e-mail in .env
docker compose up -d`;

const WAYS = [
  {
    title: "On a laptop",
    text: "The engine needs no server. You need uv and git.",
    commands: LAPTOP,
    page: "quickstart-cli",
    link: "Quickstart on a laptop",
  },
  {
    title: "On a server",
    text: "One command starts all that it needs. You need Docker.",
    commands: SERVER,
    page: "self-hosting/docker-compose",
    link: "Deploy with Docker Compose",
  },
];

/** In the dark colours of the Studio. */
export function Start() {
  return (
    <section
      id="start"
      className="dark mt-section border-border bg-background py-[calc(var(--spacing-section)*2)] text-foreground"
    >
      <div className="wrap">
        <Heading title="Start on a laptop or on a server">
          Both begin with the churn example from this page, and its 5,000 made-up customers.
        </Heading>
        <div className="grid gap-12 lg:grid-cols-2">
          {WAYS.map(({ title, text, commands, page, link }) => (
            <div key={title} className="min-w-0">
              <h3 className="text-2xl font-heading tracking-tight">{title}</h3>
              <p className="mt-1.5">{text}</p>
              <Terminal commands={commands} />
              <p>
                <TextLink href={docs(page)}>{link}</TextLink>
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
