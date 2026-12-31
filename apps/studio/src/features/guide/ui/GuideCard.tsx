import { Trans } from "@lingui/react/macro";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

import { useProgress } from "../model/use-progress";
import { GuideList, GuideProgress } from "./GuideList";

/** The guide on the first page of the project that it leads through, until everything in it is done. */
export function GuideCard({ project }: { project: string }) {
  const progress = useProgress();
  if (progress?.project !== project || progress.seen === progress.total) return null;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Getting started</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>A minute for each part. Start with the one that you came for.</Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 px-5">
        <GuideProgress {...progress} />
        <GuideList progress={progress} />
      </CardContent>
    </Card>
  );
}
