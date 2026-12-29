import { NodeTile } from "@/entities/flow";
import { StatusBadge } from "@/shared/kit";
import type { Grid } from "@/shared/lib/arrow";
import { Button } from "@/shared/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { DataTable } from "@/widgets/data-table";

const ROWS: Grid = {
  columns: [
    { name: "customer", type: "String", numeric: false },
    { name: "spend", type: "Float64", numeric: true },
    { name: "active", type: "Boolean", numeric: false },
  ],
  rows: [
    ["C-1042", 129.9, true],
    ["C-1043", 48.25, false],
    ["C-1044", 310.0, true],
  ],
};

const CODE = `def features(orders):
    # One row per customer
    return orders.unique("id")`;

/** What the settings change and this page has nothing of: a flow, a table, code and states. Nothing in it works. */
export const Preview = () => (
  <Card className="gap-4 overflow-hidden pt-5 pb-0">
    <CardHeader className="px-5">
      <CardTitle>Preview</CardTitle>
      <CardDescription>The rest of the Studio changes along.</CardDescription>
    </CardHeader>
    <CardContent className="space-y-5 border-t bg-background px-5 paper py-5" inert>
      <div className="flex items-center">
        <span className="flex items-center gap-2 rounded-lg border bg-card p-2 font-mono text-[0.8125rem] font-bold shadow-sm">
          <NodeTile type="table" /> orders
        </span>
        <span className="h-0 min-w-4 flex-1 border-t border-(--wire)" />
        <span className="flex items-center gap-2 rounded-full border bg-secondary-background p-2 pr-4 font-mono text-[0.8125rem] font-bold">
          <NodeTile type="group_by" /> features
        </span>
      </div>
      <div className="overflow-hidden rounded-lg border bg-card">
        <DataTable grid={ROWS} />
      </div>
      <pre className="overflow-hidden rounded-lg border bg-card p-3 font-mono text-[0.8125rem] leading-5 dark:bg-secondary-background">
        {CODE}
      </pre>
      <div className="flex flex-wrap gap-2">
        <StatusBadge tone="success">Succeeded</StatusBadge>
        <StatusBadge tone="info">Running</StatusBadge>
        <StatusBadge tone="warning">Outdated</StatusBadge>
        <StatusBadge tone="destructive">Failed</StatusBadge>
      </div>
      <div className="flex flex-wrap gap-3">
        <Button size="sm">Build</Button>
        <Button size="sm" variant="outline">
          Cancel
        </Button>
        <Button size="sm" variant="destructive">
          Delete
        </Button>
      </div>
    </CardContent>
  </Card>
);
