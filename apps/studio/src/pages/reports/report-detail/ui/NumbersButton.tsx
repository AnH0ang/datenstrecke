import { t } from "@lingui/core/macro";
import { SheetIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { download } from "@/shared/lib/download";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";

import { csvOf, type CsvWay } from "../model/csv";
import type { Answer } from "../model/use-report";

/** Saves the numbers of a tile for a spreadsheet, for whoever may take data along. */
export function NumbersButton({ title, answer }: { title: string; answer: Answer }) {
  const { allowed } = useEnvironment();
  if (allowed("dataset:export")) return null;
  const name = title.replaceAll(/[^\p{L}\p{N}]+/gu, "-").toLowerCase() || "numbers";
  const save = (way: CsvWay) => download(`${name}.csv`, new Blob([csvOf(answer, way)], { type: "text/csv" }));
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={t`Save the numbers of ${title} as CSV`}
          title={t`Save the numbers as CSV`}
        >
          <SheetIcon />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuItem onSelect={() => save("plain")}>
          CSV
          <span className="ml-auto text-xs text-muted-foreground">{t`For any program`}</span>
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => save("excel")}>
          {t`CSV for Excel`}
          <span className="ml-auto text-xs text-muted-foreground">{t`Writes 1234,56`}</span>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
