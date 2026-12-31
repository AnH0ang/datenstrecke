import { CheckIcon } from "lucide-react";
import type { ReactNode } from "react";

import { PageLink } from "./PageLink";

const FITS = [
  "like to work on a canvas, and still want to read in git what somebody changed",
  "want to try a change on real data before it reaches production",
  "have to explain why a model predicts what it does",
  "need pipelines on a schedule, on machines of your own",
];

const Other = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} className="underline decoration-1 underline-offset-4 hover:decoration-2">
    {children}
  </a>
);

const OTHERS: { need: string; tools: ReactNode }[] = [
  {
    need: "Hundreds of ready connectors, loops, or components to share",
    tools: (
      <>
        <Other href="https://www.knime.com">KNIME</Other> or <Other href="https://www.dataiku.com">Dataiku</Other>
      </>
    ),
  },
  { need: "All data in a warehouse, and SQL only", tools: <Other href="https://www.getdbt.com">dbt</Other> },
  {
    need: "Jobs of any kind on a schedule, not only pipelines of tables",
    tools: (
      <>
        <Other href="https://dagster.io">Dagster</Other> or <Other href="https://airflow.apache.org">Airflow</Other>
      </>
    ),
  },
  {
    need: "Answers from a model within milliseconds",
    tools: "a model server, because a scored row takes seconds here",
  },
  {
    need: "Something that has proved itself for years",
    tools: "a tool past 1.0, because our first release is from December 2026",
  },
];

export function Fit() {
  return (
    <section className="border-t">
      <div className="wrap grid grid-cols-1 gap-16 py-24 sm:py-28 lg:grid-cols-2 lg:gap-20">
        <div>
          <h2 className="title">It fits when you</h2>
          <ul className="mt-8 space-y-5 text-lg leading-relaxed">
            {FITS.map((text) => (
              <li key={text} className="flex gap-4">
                <CheckIcon className="mt-1.5 size-5 shrink-0 text-success-ink" aria-hidden />
                {text}
              </li>
            ))}
          </ul>
          <p className="mt-8 text-lg leading-relaxed">
            You know another tool? Start with <PageLink page="guides/coming-from-knime">Coming from KNIME</PageLink> or{" "}
            <PageLink page="guides/coming-from-excel">Coming from Excel</PageLink>.
          </p>
        </div>
        <div>
          <h2 className="title">Something else fits better</h2>
          <dl className="mt-8 border-t">
            {OTHERS.map(({ need, tools }) => (
              <div key={need} className="grid gap-x-8 gap-y-1 border-b py-4 sm:grid-cols-[3fr_2fr]">
                <dt className="font-semibold">{need}</dt>
                <dd className="text-muted-foreground">{tools}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}
