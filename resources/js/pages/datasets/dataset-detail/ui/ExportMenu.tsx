import { ChevronDownIcon, DownloadIcon } from "lucide-react";

import { useEnvironment } from "@/entities/environment";
import { ActionButton } from "@/shared/kit";
import { count } from "@/shared/lib/format";
import { Button } from "@/shared/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/shared/ui/dropdown-menu";

/** What a sheet of Excel holds below its header. */
const SHEET = 1_048_575;
const FILES = [
  { file: "parquet", title: "Parquet", hint: "Keeps every type" },
  { file: "csv", title: "CSV", hint: "For any program" },
  { file: "xlsx", title: "Excel", hint: "One sheet" },
];

/** Downloads the current snapshot, with all of its rows. */
export function ExportMenu({ node, rows }: { node: string; rows: number | null }) {
  const { project, env, allowed } = useEnvironment();
  const blocked = allowed("dataset:export") ?? (rows === null ? "Nothing is built yet" : undefined);
  const label = (
    <>
      <DownloadIcon /> Export <ChevronDownIcon className="opacity-60" />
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
      <DropdownMenuContent align="end" className="w-60">
        {FILES.map(({ file, title, hint }) => {
          const full = file === "xlsx" && (rows ?? 0) > SHEET;
          return (
            <DropdownMenuItem key={file} asChild disabled={full}>
              <a
                href={`/api/v1/projects/${project}/nodes/${node}/data?${new URLSearchParams({ env, file }).toString()}`}
                download
              >
                {title}
                <span className="ml-auto text-xs text-muted-foreground">
                  {full ? `At most ${count(SHEET)} rows` : hint}
                </span>
              </a>
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
