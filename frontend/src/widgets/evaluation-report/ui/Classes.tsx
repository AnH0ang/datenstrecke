import { count, metric } from "@/shared/lib/format";
import { Card, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

export type ClassScore = { label: string; precision: number; recall: number; f1: number; rows: number };

const COLUMNS = [
  ["precision", "How many of the rows that were given this class have it"],
  ["recall", "How many of the rows with this class were found"],
  ["f1", "Both in one number"],
] as const;

/** How well a classifier finds each class. An average hides a class that it never finds. */
export const Classes = ({ classes }: { classes: ClassScore[] }) => (
  <Card className="gap-4 overflow-hidden pt-5 pb-0">
    <CardHeader className="px-5">
      <CardTitle>Per class</CardTitle>
      <CardDescription>How well each class is found. An average hides a class that is missed</CardDescription>
    </CardHeader>
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="pl-5">Class</TableHead>
          {COLUMNS.map(([name, hint]) => (
            <TableHead key={name} className="text-right font-mono text-[13px]" title={hint}>
              {name}
            </TableHead>
          ))}
          <TableHead className="pr-5 text-right">Rows</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {classes.map((item) => (
          <TableRow key={item.label}>
            <TableCell className="pl-5 font-mono text-[13px]">{item.label}</TableCell>
            {COLUMNS.map(([name]) => (
              <TableCell key={name} className="text-right tabular-nums">
                {metric(item[name])}
              </TableCell>
            ))}
            <TableCell className="pr-5 text-right text-muted-foreground tabular-nums">{count(item.rows)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  </Card>
);
