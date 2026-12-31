import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { Link } from "@tanstack/react-router";

import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Spinner } from "@datenstrecke/ui/components/spinner";

import { useGuideShow } from "../model/use-guide-show";
import { useProgress } from "../model/use-progress";
import { GuideList, GuideProgress } from "./GuideList";

/** The guide on the first page of the project that it leads through, until everything in it is done. */
export function GuideCard({ project }: { project: string }) {
  const progress = useProgress();
  const show = useGuideShow();
  if (progress?.project !== project || progress.seen === progress.total) return null;
  const { done, building } = progress;
  return (
    <Card className="gap-4 py-5">
      <CardHeader className="px-5">
        <CardTitle>
          <Trans>Getting started</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>Click through all of it in a few minutes, or start with the part that you came for.</Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 px-5">
        <Button className="w-full" onClick={() => void show(project)}>
          {done.length ? t`Go on with the guide` : t`Start the guide`}
        </Button>
        <GuideProgress {...progress} />
        <GuideList progress={progress} />
        {building && (
          <p className="flex gap-2 text-xs text-muted-foreground" role="status">
            <Spinner className="mt-px size-3.5 shrink-0" />
            <span>
              <Trans>A build is running. You don't have to wait for it.</Trans>{" "}
              <Link
                to="/projects/$project/runs/$run"
                params={{ project, run: building }}
                search={{ env: "prod" }}
                className="text-info-ink hover:underline"
              >
                <Trans>Watch it</Trans>
              </Link>
            </span>
          </p>
        )}
      </CardContent>
    </Card>
  );
}
