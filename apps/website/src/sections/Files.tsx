import { Card } from "@datenstrecke/ui/components/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@datenstrecke/ui/components/tabs";

import { Code } from "../components/Code";
import { Heading } from "../components/Heading";
import { Shot } from "../components/Shot";
import query from "../images/query.png";

// The transform join_features of examples/churn/flows/features.yaml, with two long lines broken.
const YAML = `
join_features:
  type: query
  inputs: {data: customers, activity: activity}
  outputs: {data: features}
  ops:
    - join: {with: activity, on: [customer_id], how: left}
    - with_columns:
        tenure_days: DATEDIFF('day', signup_date,
          \${run.date})
        days_since_seen: DATEDIFF('day',
          CAST(last_seen AS DATE), \${run.date})
        n_events: COALESCE(n_events, 0)
        n_purchases: COALESCE(n_purchases, 0)
        spend: COALESCE(spend, 0)
    - drop: [email, signup_date, last_seen]
`;

// What `datenstrecke export join_features` prints.
const POLARS = `
import polars as pl


def join_features(data: pl.LazyFrame, activity: pl.LazyFrame) -> pl.LazyFrame:
    lf = data
    lf = lf.join(activity, on=['customer_id'], how='left', suffix='_right', maintain_order='left')
    lf = lf.with_columns(
        pl.sql_expr("DATEDIFF('day', signup_date, DATE '2026-12-27')").alias('tenure_days'),
        pl.sql_expr("DATEDIFF('day', CAST(last_seen AS DATE), DATE '2026-12-27')").alias('days_since_seen'),
        pl.sql_expr('COALESCE(n_events, 0)').alias('n_events'),
        pl.sql_expr('COALESCE(n_purchases, 0)').alias('n_purchases'),
        pl.sql_expr('COALESCE(spend, 0)').alias('spend'),
    )
    lf = lf.drop(['email', 'signup_date', 'last_seen'])
    return lf
`;

const FACTS = [
  {
    title: "Steps, SQL or Python",
    text: "A transform is a list of steps, one SQL query, or a function that takes and returns a Polars LazyFrame. One flow can mix all three.",
  },
  {
    title: "Rows after each step",
    text: "The query builder shows a sample of the data before and after the step you are on, and updates as you type.",
  },
  {
    title: "Checked before it runs",
    text: "datenstrecke works out the columns of every table without reading any data, so a typo shows up right away and not halfway through a build.",
  },
];

export function Files() {
  return (
    <section id="files" className="wrap py-section">
      <Heading title="The Studio writes files, and so can you">
        A project is a git repository with YAML flows, Python functions and notebooks. What you click together ends up
        in those files. A flow that you wrote by hand opens on the canvas.
      </Heading>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)]">
        <Card className="min-w-0 gap-0 overflow-hidden py-0 shadow-xl">
          <Tabs defaultValue="yaml" className="min-h-0 flex-1 gap-0">
            <div className="border-b bg-secondary p-3">
              <TabsList aria-label="The step join_features as code">
                <TabsTrigger value="yaml">features.yaml</TabsTrigger>
                <TabsTrigger value="polars">As Polars code</TabsTrigger>
              </TabsList>
            </div>
            {/* Marked is the step that is selected in the picture next to it. */}
            <TabsContent value="yaml" className="overflow-auto">
              <Code
                code={YAML}
                marked={[7, 14]}
                strong={/^(join_features|(?: {2}| {4}- )(?:type|inputs|outputs|ops|join|with_columns|drop))(?=:)/}
              />
            </TabsContent>
            <TabsContent value="polars" className="overflow-auto">
              <Code code={POLARS} marked={[7, 13]} strong={/\b(import|as|def|return)\b/} />
            </TabsContent>
          </Tabs>
        </Card>
        <Shot
          src={query}
          width={2000}
          height={1440}
          frame="self-start"
          // On a phone the left side is enough to read, and all of it would be too small.
          className="object-cover object-top-left max-sm:aspect-[4/4.6]"
          alt="The same step in the query builder: the ops Join, Add columns and Drop columns on the left, the new columns as expressions, and the rows after the selected op below."
        />
      </div>
      <ul className="mt-12 grid gap-x-12 gap-y-8 lg:mt-14 lg:grid-cols-3">
        {FACTS.map(({ title, text }) => (
          <li key={title}>
            <h3 className="text-heading font-heading">{title}</h3>
            <p className="mt-2">{text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
