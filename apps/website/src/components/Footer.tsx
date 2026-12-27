import { docs, REPOSITORY } from "../links";
import { Brand } from "./Brand";

export function Footer() {
  return (
    <footer className="border-t bg-secondary py-10">
      <div className="wrap flex flex-wrap items-center gap-x-12 gap-y-5">
        <Brand />
        <nav aria-label="Footer" className="flex flex-wrap gap-x-7 gap-y-1 text-base [&>a:hover]:underline">
          <a href={docs("overview")}>Docs</a>
          <a href={docs("quickstart")}>Quickstart</a>
          <a href={docs("self-hosting/docker-compose")}>Self-hosting</a>
          <a href={docs("reference/cli")}>Command line</a>
          <a href={REPOSITORY}>GitHub</a>
        </nav>
        <p className="basis-full text-[0.9375rem]">Built on Polars, scikit-learn, marimo, MLflow and Temporal.</p>
      </div>
    </footer>
  );
}
