"""A large project that is the same on every run. A change to an example of the repository must not move a benchmark."""

MANIFEST = """\
version: 2
project: shop
description: Sales of every region.

params:
  since:
    type: date
    default: 2026-01-01
    description: First day that counts.

triggers:
  nightly:
    cron: "0 5 * * *"
    timezone: Europe/Berlin
    build: [report_0]
"""

FLOW = """\
description: Sales of region {n}.

datasets:
  orders_{n}:
    connection: files
    path: orders.parquet

  customers_{n}:
    connection: files
    path: customers.parquet

  spend_{n}:
    description: What every customer of the region spent.   # one row per customer
    columns:
      customer_id: Key of the customer.
      spend: Sum of all orders.
    checks:
      - unique: [customer_id]
      - not_null: [customer_id, spend]
      - expr: spend >= 0
      - row_count: {{min: 1}}

  report_{n}:
    connection: files
    path: out/report_{n}.parquet

transforms:
  clean_{n}:
    type: query
    description: Drops what is too old, and adds the net amount.
    inputs: {{data: orders_{n}}}
    outputs: {{data: cleaned_{n}}}
    ops:
      - filter: day >= ${{params.since}}
      - with_columns:
          net: amount / 1.19
          month: DATE_PART('month', day)
          late: DATEDIFF('day', day, ${{run.date}}) > 30
      - drop: [note]

  sum_up_{n}:
    type: query
    inputs: {{data: cleaned_{n}, customers: customers_{n}}}
    outputs: {{data: spend_{n}}}
    ops:
      - group_by:
          by: [customer_id]
          agg:
            orders: COUNT(*)
            spend: SUM(amount)
            last_day: MAX(day)
      - join: {{with: customers, on: [customer_id], how: left}}
      - sort: [customer_id]

  rank_{n}:
    type: sql
    inputs: {{s: spend_{n}{before}}}
    outputs: {{data: ranked_{n}}}
    query: |
      SELECT country, COUNT(*) AS customers, SUM(spend) AS spend
      FROM s
      GROUP BY country
      ORDER BY spend DESC

  export_{n}:
    type: sync
    inputs: {{data: ranked_{n}}}
    outputs: {{data: report_{n}}}
"""


def files_make(flows: int) -> dict[str, str]:
    """The files of a project. Every flow has ten nodes and reads from the one before."""
    texts = {
        f"flows/region_{n}.yaml": FLOW.format(n=n, before=f", before: ranked_{n - 1}" if n else "")
        for n in range(flows)
    }
    # Every project has a lockfile of this size, which most requests read as well.
    lock = "".join(f'[[package]]\nname = "package-{n}"\nversion = "1.{n}.0"\n\n' for n in range(12_000))
    return {"datenstrecke.yaml": MANIFEST, "uv.lock": lock, **texts}
