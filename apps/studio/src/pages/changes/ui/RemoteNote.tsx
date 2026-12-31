import { t } from "@lingui/core/macro";
import { Trans } from "@lingui/react/macro";
import { TriangleAlertIcon } from "lucide-react";

import type { ChangeGetOutput } from "@/shared/api";
import { ActionButton } from "@/shared/kit";
import { Alert, AlertDescription, AlertTitle } from "@datenstrecke/ui/components/alert";

type Props = {
  held: NonNullable<ChangeGetOutput["remote"]>["held"][number];
  blocked: string | undefined;
  pending: boolean;
  onMerge: () => void;
};

/** Commits of the git host that did not come here by themselves, and the way to take them along. */
export function RemoteNote({ held, blocked, pending, onMerge }: Props) {
  const conflicts = Object.keys(held.conflicts).length > 0;
  return (
    <Alert>
      <TriangleAlertIcon />
      <AlertTitle>
        {held.source === "remote"
          ? t`This branch is another one on the git host`
          : t`main of the git host is held back`}
      </AlertTitle>
      <AlertDescription>
        <p className="wrap-break-word">{held.problem}</p>
        {conflicts ? (
          <p>
            <Trans>Resolve the lines below. The git host gets the result.</Trans>
          </p>
        ) : (
          held.mergeable && (
            <>
              {held.source === "remote-main" && (
                <p>
                  <Trans>Merge it into this branch, correct what is wrong, and publish the branch.</Trans>
                </p>
              )}
              <ActionButton
                size="sm"
                variant="outline"
                className="mt-2"
                blocked={blocked}
                disabled={pending}
                onClick={onMerge}
              >
                <Trans>Merge it into this branch</Trans>
              </ActionButton>
            </>
          )
        )}
      </AlertDescription>
    </Alert>
  );
}
