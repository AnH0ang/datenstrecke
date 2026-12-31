import { Trans } from "@lingui/react/macro";

import { docsAddress } from "@/shared/config";
import { Card, CardAction, CardDescription, CardHeader, CardTitle } from "@datenstrecke/ui/components/card";
import { Switch } from "@datenstrecke/ui/components/switch";

import { useUsageAnswer } from "../model/use-answer";

/** Where somebody changes the answer to `UsageNotice`. */
export function UsageCard({ allowed }: { allowed: boolean }) {
  const answer = useUsageAnswer();
  return (
    <Card className="py-5">
      <CardHeader className="px-5">
        <CardTitle id="usage-switch">
          <Trans>Usage data</Trans>
        </CardTitle>
        <CardDescription>
          <Trans>
            Your clicks, errors and masked recordings of the screen go to PostHog, with your name and e-mail address.
          </Trans>{" "}
          <a
            href={docsAddress("self-hosting/usage-data")}
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-4"
          >
            <Trans>What exactly is sent</Trans>
          </a>
        </CardDescription>
        <CardAction>
          <Switch
            aria-labelledby="usage-switch"
            checked={allowed}
            disabled={answer.isPending}
            onCheckedChange={(next) => answer.mutate({ body: { allowed: next } })}
          />
        </CardAction>
      </CardHeader>
    </Card>
  );
}
