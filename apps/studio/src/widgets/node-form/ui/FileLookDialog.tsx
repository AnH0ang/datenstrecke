import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { errorText, fileLookOptions } from "@/shared/api";
import { Alert, AlertDescription } from "@datenstrecke/ui/components/alert";
import { Button } from "@datenstrecke/ui/components/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@datenstrecke/ui/components/dialog";
import { Skeleton } from "@datenstrecke/ui/components/skeleton";

import { type FileLook, headerMove, lookWords } from "../model/file-look";
import { Choice } from "./inputs";

type Props = {
  connection: string;
  path: string;
  /** The sheet that the dataset reads. Empty is the first one. */
  sheet: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onUse: (look: FileLook) => void;
};

/** The first lines of a file as they stand there, to say which one names the columns. */
export const FileLookDialog = (props: Props) => (
  <Dialog open={props.open} onOpenChange={props.onOpenChange}>
    <DialogContent className="flex max-h-[85vh] flex-col sm:max-w-3xl">
      {props.open && <FileLines {...props} />}
    </DialogContent>
  </Dialog>
);

function FileLines({ connection, path, sheet: first, onOpenChange, onUse }: Props) {
  const { project, query } = useEnvironment();
  const [sheet, setSheet] = useState(first);
  const [moved, setMoved] = useState<number>();
  const { data, error, isFetching } = useQuery({
    ...fileLookOptions({ path: { project, name: connection }, query: { ...query, path, sheet } }),
    staleTime: 0,
    retry: false,
  });
  const look = data && (moved === undefined ? data : headerMove(data, moved));
  const words = look && lookWords(look, path);
  return (
    <>
      <DialogHeader>
        <DialogTitle className="truncate font-mono">{path}</DialogTitle>
        <DialogDescription>
          <Trans>The first lines as they stand in the file. Click the one with the names of the columns.</Trans>
        </DialogDescription>
      </DialogHeader>
      {look && look.sheets.length > 1 && (
        <Choice
          label={t`Sheet`}
          value={look.sheet}
          options={look.sheets.map((name) => ({ value: name, label: name }))}
          onChange={(name) => {
            setMoved(undefined);
            setSheet(name);
          }}
        />
      )}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{errorText(error)}</AlertDescription>
        </Alert>
      )}
      {!look && isFetching && <Skeleton className="h-64" />}
      {look && look.lines.length === 0 && (
        <p className="text-sm text-muted-foreground">
          <Trans>There is nothing in it.</Trans>
        </p>
      )}
      {look && look.lines.length > 0 && (
        <div className={cn("min-h-0 flex-1 overflow-auto rounded-lg border", isFetching && "opacity-60")}>
          <table className="w-full text-sm">
            {look.letters.length > 0 && (
              <thead className="sticky top-0 border-b bg-card text-xs text-muted-foreground">
                <tr>
                  <th scope="col" aria-label={t`Line`} />
                  {look.letters.map((letter) => (
                    <th key={letter} scope="col" className="px-2 py-1 text-left font-normal">
                      {letter}
                    </th>
                  ))}
                </tr>
              </thead>
            )}
            <tbody>
              {look.lines.map(({ number, cells }) => (
                <tr
                  key={number}
                  className={cn(
                    "cursor-pointer border-b border-border/20 last:border-b-0",
                    number === look.header ? "on-main font-bold" : "hover:bg-accent",
                    // What stands above the header is left out.
                    number < look.header && "text-muted-foreground line-through",
                  )}
                  onClick={() => setMoved(number)}
                >
                  <th scope="row" className="w-10 px-1 py-0.5 text-right font-normal">
                    <button
                      type="button"
                      className="w-full rounded-sm px-1.5 py-0.5 text-right font-mono text-xs tabular-nums"
                      aria-label={t`Line ${number} names the columns`}
                      aria-pressed={number === look.header}
                    >
                      {number}
                    </button>
                  </th>
                  {cells.map((cell, index) => (
                    // oxlint-disable-next-line react/no-array-index-key -- a cell has nothing but its place
                    <td key={index} className="max-w-56 truncate px-2 py-1 font-mono text-[0.8125rem]" title={cell}>
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <DialogFooter className="items-center">
        <span className="mr-auto text-sm text-muted-foreground" role="status">
          {look && (words ? t`Read as: ${words}` : t`It needs no settings`)}
        </span>
        <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
          <Trans>Cancel</Trans>
        </Button>
        <Button
          type="button"
          disabled={!look || isFetching}
          onClick={() => {
            if (look) onUse(look);
            onOpenChange(false);
          }}
        >
          <Trans>Use these settings</Trans>
        </Button>
      </DialogFooter>
    </>
  );
}
