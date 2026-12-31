import { Link } from "@tanstack/react-router";

import { DEMO, REPOSITORY } from "@/shared/config";
import { LegalLinks } from "@/shared/ui";

import { Dachshund } from "./Dachshund";

const GROUPS = [
  {
    title: "Get started",
    pages: [
      { page: "quickstart", label: "Quickstart" },
      { page: "examples", label: "Example projects" },
      { page: "guides/coming-from-knime", label: "Switch from KNIME" },
      { page: "guides/coming-from-excel", label: "Switch from Excel" },
    ],
  },
  {
    title: "Use it",
    pages: [
      { page: "build/edit-flows", label: "Build flows" },
      { page: "models/train", label: "Train models" },
      { page: "operate/explore-data", label: "Explore data" },
      { page: "operate/reports", label: "Make reports" },
    ],
  },
  {
    title: "Host it",
    pages: [
      { page: "self-hosting/docker-compose", label: "Docker Compose" },
      { page: "self-hosting/kubernetes", label: "Kubernetes" },
      { page: "self-hosting/configuration", label: "Configuration" },
      { page: "self-hosting/architecture", label: "Architecture" },
    ],
  },
  {
    title: "Look it up",
    pages: [
      { page: "reference/cli", label: "Command line" },
      { page: "reference/python-api", label: "Python API" },
      { page: "reference/http-api", label: "HTTP API" },
      { page: "reference/mcp", label: "MCP server" },
    ],
  },
];
const PROJECT = [
  { url: DEMO, label: "Demo" },
  { url: REPOSITORY, label: "GitHub" },
  { url: `${REPOSITORY}/issues`, label: "Issues" },
  { url: `${REPOSITORY}/blob/main/LICENSE`, label: "Apache License 2.0" },
];
const LINK = "underline-offset-4 hover:underline";

/** The end of the line: where to go next, and the dog of the logo as a train on the last rails. */
export function Footer() {
  return (
    <footer className="overflow-hidden border-t bg-sidebar">
      <nav aria-label="Pages" className="wrap grid grid-cols-2 gap-x-6 gap-y-10 py-16 sm:grid-cols-4 sm:py-20">
        {GROUPS.map(({ title, pages }) => (
          <div key={title}>
            <h2 className="font-bold">{title}</h2>
            <ul className="mt-4 space-y-2.5">
              {pages.map(({ page, label }) => (
                <li key={page}>
                  <Link to="/docs/$/" params={{ _splat: page }} className={LINK}>
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="wrap">
        <Dachshund className="w-full" />
      </div>
      <div className="rails" />
      <div className="wrap flex flex-wrap justify-between gap-x-10 gap-y-3 py-7 text-sm">
        <div className="flex flex-wrap gap-x-7 gap-y-3">
          <p>Copyright 2026 An Hoang</p>
          <LegalLinks />
        </div>
        <ul className="flex flex-wrap gap-x-7 gap-y-3">
          <li>
            <Link to="/docs/$/" params={{ _splat: "reference/changelog" }} className={LINK}>
              Changelog
            </Link>
          </li>
          {PROJECT.map(({ url, label }) => (
            <li key={url}>
              <a href={url} className={LINK}>
                {label}
              </a>
            </li>
          ))}
        </ul>
      </div>
    </footer>
  );
}
