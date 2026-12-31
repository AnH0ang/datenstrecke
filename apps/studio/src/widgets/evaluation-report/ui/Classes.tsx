import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";

import { count, metric } from "@/shared/lib/format";
import { Card, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import type { ClassScore } from "../model/report";

const COLUMNS = [
  ["precision", t`How many of the rows that were given this class have it`],
  ["recall", t`How many of the rows with this class were found`],
  ["f1", t`Both in one number`],
] as const;

/** How well a classifier finds each class. An average hides a class that it never finds. */
export const Classes = ({ classes }: { classes: ClassScore[] }) => (
  <Card className="gap-4 overflow-hidden pt-5 pb-0">
    <CardHeader className="px-5">
      <CardTitle>
        <Trans>Per class</Trans>
      </CardTitle>
      <CardDescription>
        <Trans>How well each class is found. An average hides a class that is missed</Trans>
      </CardDescription>
    </CardHeader>
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="pl-5">
            <Trans>Class</Trans>
          </TableHead>
          {COLUMNS.map(([name, hint]) => (
            <TableHead key={name} className="text-right font-mono text-[0.8125rem]" title={hint}>
              {name}
            </TableHead>
          ))}
          <TableHead className="pr-5 text-right">
            <Trans>Rows</Trans>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {classes.map((item) => (
          <TableRow key={item.label}>
            <TableCell className="pl-5 font-mono text-[0.8125rem]">{item.label}</TableCell>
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
