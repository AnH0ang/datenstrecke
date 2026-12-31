import { Trans } from "@lingui/react/macro";
import { useSearch } from "@tanstack/react-router";

import { docsAddress } from "@/shared/config";
import { Button } from "@datenstrecke/ui/components/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";

import { useUsageAnswer } from "../model/use-answer";

/** The question stays until it is answered, but blocks nothing. Both answers look alike, so that neither is pushed. */
export function UsageNotice() {
  const answer = useUsageAnswer();
  // Nobody sits in front of a report that fills a screen on the wall.
  const { full = false } = useSearch({ strict: false }) as { full?: boolean };
  if (full) return null;
  return (
    <Card
      role="region"
      aria-labelledby="usage-title"
      className="fixed inset-x-4 bottom-4 z-30 mx-auto max-w-lg gap-3 py-4 shadow-lg print:hidden"
    >
      <CardHeader className="px-4">
        <CardTitle id="usage-title">
          <Trans>Help to improve the Studio?</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            If you agree, PostHog gets the pages you open, your clicks and errors, together with your name and e-mail
            address. It also gets recordings of the screen, in which every text is masked. Nothing from your data is
            sent. You can change your answer under Account.
          </Trans>
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center gap-2 px-4">
        <Button
          size="sm"
          variant="outline"
          disabled={answer.isPending}
          onClick={() => answer.mutate({ body: { allowed: true } })}
        >
          <Trans>Allow</Trans>
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={answer.isPending}
          onClick={() => answer.mutate({ body: { allowed: false } })}
        >
          <Trans>Don't allow</Trans>
        </Button>
        <Button asChild size="sm" variant="link" className="ml-auto px-0">
          <a href={docsAddress("self-hosting/usage-data")} target="_blank" rel="noreferrer">
            <Trans>What exactly is sent</Trans>
          </a>
        </Button>
      </CardContent>
    </Card>
  );
}
