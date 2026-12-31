import { t } from "@lingui/core/macro";
import { SheetIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { download } from "@/shared/lib/download";
import { Button } from "@datenstrecke/ui/components/button";

import { csvOf } from "../model/csv";
import type { Answer } from "../model/use-report";

/** Saves the numbers of a tile for a spreadsheet, for whoever may take data along. */
export function NumbersButton({ title, answer }: { title: string; answer: Answer }) {
  const { allowed } = useEnvironment();
  if (allowed("dataset:export")) return null;
  const name = title.replaceAll(/[^\p{L}\p{N}]+/gu, "-").toLowerCase() || "numbers";
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={t`Save the numbers of ${title} as CSV`}
      title={t`Save the numbers as CSV`}
      onClick={() => download(`${name}.csv`, new Blob([csvOf(answer)], { type: "text/csv" }))}
    >
      <SheetIcon />
    </Button>
  );
}
