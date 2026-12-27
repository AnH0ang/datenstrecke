import { docs, REPOSITORY } from "../links";
import { Brand } from "./Brand";
import { ButtonLink } from "./ButtonLink";

export function Header() {
  return (
    <header className="sticky top-0 z-10 border-b bg-card">
      <div className="wrap flex min-h-16 items-center gap-10">
        <Brand />
        {/* The footer has the same links, for a phone. */}
        <nav aria-label="Main" className="hidden gap-7 text-base sm:flex [&>a:hover]:underline">
          <a href={docs("overview")}>Docs</a>
          <a href={docs("examples")}>Examples</a>
          <a href={docs("self-hosting/docker-compose")}>Self-hosting</a>
          <a href={REPOSITORY}>GitHub</a>
        </nav>
        <span className="ml-auto">
          <ButtonLink look="small" href={docs("quickstart")}>
            Get started
          </ButtonLink>
        </span>
      </div>
    </header>
  );
}
