import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { ChevronDownIcon, DownloadIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { ActionButton } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import { Button } from "@datenstrecke/ui/components/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@datenstrecke/ui/components/dropdown-menu";

/** What a sheet of Excel holds below its header. */
const SHEET = 1_048_575;
const FILES = [
  { file: "parquet", title: "Parquet", hint: t`Keeps every type` },
  { file: "csv", title: "CSV", hint: t`For any program` },
  { file: "csv", title: t`CSV for Excel`, hint: t`Writes 1234,56`, comma: true },
  { file: "xlsx", title: "Excel", hint: t`One sheet` },
];

type Props = { node: string; rows: number | null; snapshot: string };

/** Downloads the current snapshot, or an older one, with all of its rows. */
export function ExportMenu({ node, rows, snapshot }: Props) {
  const { project, env, allowed } = useEnvironment();
  const address = (file: string, comma = false) =>
    new URLSearchParams({
      env,
      file,
      ...(snapshot ? { snapshot } : {}),
      ...(comma ? { decimal_comma: "true" } : {}),
    }).toString();
  const blocked = allowed("dataset:export") ?? (rows === null ? t`Nothing is built yet` : undefined);
  const label = (
    <>
      <DownloadIcon /> <Trans>Export</Trans> <ChevronDownIcon className="opacity-60" />
    </>
  );
  if (blocked)
    return (
      <ActionButton variant="outline" blocked={blocked}>
        {label}
      </ActionButton>
    );
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline">{label}</Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        {FILES.map(({ file, title, hint, comma }) => {
          const full = file === "xlsx" && (rows ?? 0) > SHEET;
          return (
            <DropdownMenuItem key={title} asChild disabled={full}>
              <a href={`/api/v1/projects/${project}/nodes/${node}/data?${address(file, comma)}`} download>
                {title}
                <span className="ml-auto text-xs text-muted-foreground">
                  {full ? t`At most ${count(SHEET)} rows` : hint}
                </span>
              </a>
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
