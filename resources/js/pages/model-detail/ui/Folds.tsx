import type { Training } from "@/shared/api";
import { metric, plural, spread } from "@/shared/lib/format";
import { Card, CardDescription, CardHeader, CardTitle } from "@/shared/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/shared/ui/table";

import { scaleOf, Strip } from "./Strip";

/** Each metric of a version over the parts of the rows that were held out. */
export function Folds({ training }: { training: Training }) {
  const { folds } = training;
  const names = Object.keys(folds[0] ?? {});
  return (
    <Card className="gap-4 overflow-hidden pt-5 pb-0">
      <CardHeader className="px-5">
        <CardTitle>Metrics per fold</CardTitle>
        <CardDescription>
          The version was measured {plural(folds.length, "time")}, each time on other rows. A wide spread says that the
          score depends on the rows
        </CardDescription>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="pl-5">Metric</TableHead>
            <TableHead className="text-right">Mean</TableHead>
            <TableHead className="text-right">Spread</TableHead>
            <TableHead className="text-right">Lowest</TableHead>
            <TableHead className="hidden w-2/5 sm:table-cell" aria-label="Folds" />
            <TableHead className="pr-5 text-right">Highest</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {names.map((name) => {
            const values = folds.flatMap((fold) => (fold[name] === undefined ? [] : [fold[name]]));
            const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
            return (
              <TableRow key={name}>
                <TableCell className="pl-5 font-mono text-[0.8125rem]">{name}</TableCell>
                <TableCell className="text-right font-bold tabular-nums">{metric(mean)}</TableCell>
                <TableCell className="text-right tabular-nums">± {metric(spread(values), mean)}</TableCell>
                <TableCell className="text-right text-muted-foreground tabular-nums">
                  {metric(Math.min(...values))}
                </TableCell>
                <TableCell className="hidden sm:table-cell">
                  <Strip values={values} mean={mean} {...scaleOf(values)} />
                </TableCell>
                <TableCell className="pr-5 text-right text-muted-foreground tabular-nums">
                  {metric(Math.max(...values))}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Card>
  );
}
