import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { ChevronDownIcon, DownloadIcon } from "lucide-react";
import { toast } from "sonner";

import { useEnvironment } from "@/entities/environment";
import { errorText, queryExport } from "@/shared/api";
import { ActionButton } from "@/shared/kit";
import { download } from "@/shared/lib/download";
import { count } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";
import { Spinner } from "@datenstrecke/ui/components/spinner";

/** What a sheet of Excel holds below its header. */
const SHEET = 1_048_575;
const FILES = [
  { file: "csv", title: "CSV", hint: t`For any program`, comma: false },
  { file: "csv", title: t`CSV for Excel`, hint: t`Writes 1234,56`, comma: true },
  { file: "xlsx", title: "Excel", hint: t`One sheet`, comma: false },
  { file: "parquet", title: "Parquet", hint: t`Keeps every type`, comma: false },
] as const;

/** Downloads all rows of a result, also the ones that the table does not show. */
export function ResultMenu({ query: text, rows }: { query: string; rows: number }) {
  const { path, query, allowed } = useEnvironment();
  const save = useMutation({
    mutationFn: async ({ file, comma }: Pick<(typeof FILES)[number], "file" | "comma">) => {
      const body = { query: text, file, decimal_comma: comma };
      const { data } = await queryExport({ path, query, body, parseAs: "blob", throwOnError: true });
      download(`result.${file}`, data as Blob);
    },
    onError: (error) => toast.error(errorText(error)),
  });
  const label = (
    <>
      {save.isPending ? <Spinner /> : <DownloadIcon />} <Trans>Download</Trans>{" "}
      <ChevronDownIcon className="opacity-60" />
    </>
  );
  const blocked = allowed("dataset:export");
  if (blocked)
    return (
      <ActionButton variant="outline" size="sm" blocked={blocked}>
        {label}
      </ActionButton>
    );
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm" disabled={save.isPending}>
          {label}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        {FILES.map(({ file, title, hint, comma }) => {
          const full = file === "xlsx" && rows > SHEET;
          return (
            <DropdownMenuItem key={title} disabled={full} onSelect={() => save.mutate({ file, comma })}>
              {title}
              <span className="ml-auto text-xs text-muted-foreground">
                {full ? t`At most ${count(SHEET)} rows` : hint}
              </span>
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
