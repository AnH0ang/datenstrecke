import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { useMutation } from "@tanstack/react-query";
import { cn } from "cn";
import { FileUpIcon } from "lucide-react";
import { useRef, useState } from "react";

import { useEnvironment } from "@/entities/environment";
import { errorText, modelFileScore, type Version } from "@/shared/api";
import { download } from "@/shared/lib/download";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { scoredName } from "../model/scored-name";

/** Drop a file, get it back with predictions. */
export function FileScoreCard({ node, version }: { node: string; version: Version }) {
  const { project, query } = useEnvironment();
  const [over, setOver] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const score = useMutation({
    mutationFn: async (file: File) => {
      const { data } = await modelFileScore({
        path: { project, node, fingerprint: version.snapshot.fingerprint },
        query,
        body: { file },
        parseAs: "blob",
        throwOnError: true,
      });
      download(scoredName(file.name), data as Blob);
      return scoredName(file.name);
    },
  });
  const take = (files: FileList | null) => {
    const file = files?.[0];
    if (file && !score.isPending) score.mutate(file);
  };
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Score a file</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            Version {version.version} adds its predictions to the rows, and you get the file back. Nothing of it is
            kept.
          </Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 px-5">
        <div
          className={cn(
            "flex flex-col items-center gap-3 rounded-md border border-dashed bg-secondary-background p-6 text-center",
            over && "bg-accent",
          )}
          onDragOver={(event) => {
            event.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(event) => {
            event.preventDefault();
            setOver(false);
            take(event.dataTransfer.files);
          }}
        >
          <p className="text-sm">
            <Trans>
              Drop a CSV, Excel or Parquet file here, with up to 20 MB and 100,000 rows. It needs the columns{" "}
              <span className="font-mono text-[0.8125rem] wrap-anywhere">{version.features.join(", ")}</span>.
            </Trans>
          </p>
          <Button variant="outline" disabled={score.isPending} onClick={() => field.current?.click()}>
            {score.isPending ? <Spinner /> : <FileUpIcon />} {score.isPending ? t`Scoring…` : t`Choose a file`}
          </Button>
          <input
            ref={field}
            type="file"
            hidden
            aria-label={t`File to score`}
            accept=".csv,.xlsx,.parquet"
            onChange={(event) => {
              take(event.target.files);
              event.target.value = "";
            }}
          />
        </div>
        <p className="text-sm empty:hidden" aria-live="polite">
          {score.error ? (
            <span className="text-destructive-ink">{errorText(score.error)}</span>
          ) : (
            score.data && (
              <Trans>
                Saved as <span className="font-mono text-[0.8125rem]">{score.data}</span>
              </Trans>
            )
          )}
        </p>
      </CardContent>
    </Card>
  );
}
