import type { ReactNode } from "react";

import { TITLE } from "../components/Heading";
import { TextLink } from "../components/TextLink";
import { docs } from "../links";

const QUESTIONS: { question: string; answer: ReactNode }[] = [
  {
    question: "Which data can it read and write?",
    answer: (
      <>
        Files such as Parquet, CSV, JSON, Excel and Arrow, and tables in Delta or Iceberg, from Amazon S3, Google Cloud
        Storage, Azure or a local folder. It also connects to SQL databases such as PostgreSQL.{" "}
        <TextLink href={docs("reference/file-formats")}>All file formats</TextLink>
      </>
    ),
  },
  {
    question: "Do I need to know Polars?",
    answer:
      "No. The query builder and SQL cover most transformations, and both run as Polars plans. If you do know it, a Python step gets a LazyFrame and returns one.",
  },
  {
    question: "What happens to my work if I stop using it?",
    answer: (
      <>
        You keep a git repository. The snapshots are Parquet files, the steps are Python functions, and{" "}
        <code className="font-mono">datenstrecke export</code> prints a query as plain Polars code.
      </>
    ),
  },
  {
    question: "What does it not do yet?",
    answer:
      "Partitions and backfills, online serving, column lineage and a Helm chart are not built yet. Version 1.0 is still ahead, so file formats can change between releases.",
  },
  {
    question: "What does the name mean?",
    answer:
      "Daten is German for data, and a Strecke is a stretch of road or railway line. Data gets on at one end and arrives at the other as something useful.",
  },
];

export function Questions() {
  return (
    <section
      id="questions"
      className="wrap grid gap-8 py-[calc(var(--spacing-section)*2)] lg:grid-cols-[minmax(0,4fr)_minmax(0,8fr)]"
    >
      <h2 className={TITLE}>Questions</h2>
      <div className="border-t">
        {QUESTIONS.map(({ question, answer }) => (
          <details key={question} className="group border-b">
            <summary className="flex list-none justify-between gap-4 py-4.5 text-[1.1875rem] font-bold tracking-[-0.01em] after:flex-none after:font-medium after:content-['+'] group-open:after:content-['\2212'] [&::-webkit-details-marker]:hidden">
              {question}
            </summary>
            <p className="max-w-[42em] pb-6">{answer}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
