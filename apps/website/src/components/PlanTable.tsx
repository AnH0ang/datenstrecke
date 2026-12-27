import { Badge } from "@datenstrecke/ui/components/badge";
import { Card } from "@datenstrecke/ui/components/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@datenstrecke/ui/components/table";

import type { Row } from "../plans";
import { FILLS } from "./Flow";

/** The three columns just fit on a phone. */
const CELL = "max-sm:px-2 max-sm:first:pl-2.5 max-sm:last:pr-2";

export function PlanTable({ plan }: { plan: Row[] }) {
  return (
    <Card className="mt-4 gap-0 overflow-hidden py-0">
      <Table className="max-sm:text-xs">
        <TableHeader>
          <TableRow>
            <TableHead className={CELL}>Step</TableHead>
            <TableHead className={CELL}>Action</TableHead>
            <TableHead className={CELL}>Reason</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {plan.map(({ step, action, reason }) => (
            <TableRow key={step}>
              <TableCell className={`font-mono font-semibold ${CELL}`}>{step}</TableCell>
              <TableCell className={CELL}>
                <Badge className={`sm:min-w-14 ${FILLS[action]}`}>{action}</Badge>
              </TableCell>
              {/* On a phone the reason takes two lines. */}
              <TableCell className={`whitespace-normal ${CELL}`}>{reason}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
