import { Link } from "@tanstack/react-router";

import { DEMO, REPOSITORY, siteUrl } from "@/shared/config";

const PAGES = [
  { page: "", label: "Documentation" },
  { page: "examples", label: "Example projects" },
  { page: "self-hosting/docker-compose", label: "Self-hosting" },
  { page: "reference/cli", label: "Command line" },
  { page: "reference/http-api", label: "HTTP API" },
  { page: "reference/changelog", label: "Changelog" },
];
const LINK = "underline-offset-4 hover:underline";

export function Footer() {
  return (
    <footer className="border-t bg-sidebar">
      <div className="wrap flex flex-wrap items-center gap-x-10 gap-y-6 py-10">
        <span className="flex items-center gap-2 font-bold">
          <img src={siteUrl("/logo.svg")} alt="" width={28} height={28} />
          datenstrecke
        </span>
        <nav aria-label="Pages" className="flex flex-wrap gap-x-7 gap-y-3">
          {PAGES.map(({ page, label }) => (
            <Link key={label} to="/docs/$/" params={{ _splat: page }} className={LINK}>
              {label}
            </Link>
          ))}
          <a href={DEMO} className={LINK}>
            Demo
          </a>
          <a href={REPOSITORY} className={LINK}>
            GitHub
          </a>
        </nav>
      </div>
    </footer>
  );
}
